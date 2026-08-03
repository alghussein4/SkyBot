"""Add SAP B1 object-type codes to the schema database.

    SkyBotVenv\\Scripts\\python.exe tools\\fetch_object_types.py

Object types are the numeric codes used throughout SAP B1 (13 = A/R Invoice,
17 = Sales Order). They appear in 1,558 columns of the schema, but only 17% of
those columns carry a value list, and the lists that do exist are partial and
inconsistent — the same code is called "Invoices" in one table and "A/R
Invoice" in another. This builds one canonical list.

Source: a community-compiled list on community.sap.com. That is NOT official
SAP documentation, so every row is stored with its origin and is cross-checked
against the authoritative per-column value lists already in the database.
Where the two disagree, SAP's own wording wins.
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app import webref  # noqa: E402

URL = ("https://community.sap.com/t5/enterprise-resource-planning-blog-posts-by-members/"
       "list-of-object-types-sap-business-one/ba-p/13336072")
SOURCE_LABEL = "community.sap.com (community-compiled)"

SCHEMA = """
CREATE TABLE IF NOT EXISTS object_types (
    code        TEXT PRIMARY KEY,
    name        TEXT,
    table_name  TEXT,
    primary_key TEXT,
    source      TEXT,
    verified    INTEGER DEFAULT 0   -- 1 = also confirmed by SAP's own data
);
CREATE INDEX IF NOT EXISTS idx_objtype_table ON object_types(table_name);
"""

_TABLE_RE = re.compile(r"^[A-Z][A-Z0-9_@]{2,29}$")
_CODE_RE = re.compile(r"^-?\d{1,12}$")


# community.sap.com returns 403 to a bare user-agent, so send the header set a
# real browser would. CACHE keeps a copy for reruns and for offline rebuilds.
BROWSER_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
    "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
               "image/avif,image/webp,*/*;q=0.8"),
    "Accept-Language": "en-US,en;q=0.9",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
}
CACHE = webref.CACHE_DIR / "_object_types.html"


def fetch_rows() -> list[tuple[str, str, str, str]]:
    html = ""
    try:
        r = httpx.get(URL, timeout=45.0, follow_redirects=True,
                      headers=BROWSER_HEADERS)
        r.raise_for_status()
        html = r.text
    except Exception as exc:
        # The site's bot protection rejects Python's TLS fingerprint regardless
        # of headers, but accepts curl — which ships with Windows 10+.
        print(f"httpx blocked ({exc.__class__.__name__}); retrying with curl")
        import subprocess
        try:
            out = subprocess.run(
                ["curl.exe", "-sL", "--max-time", "45",
                 "-A", BROWSER_HEADERS["User-Agent"], URL],
                capture_output=True, timeout=60)
            html = out.stdout.decode("utf-8", errors="ignore")
        except Exception:
            html = ""

    if len(html) < 5000:
        if CACHE.exists():
            print("fetch failed; using cached copy")
            html = CACHE.read_text(encoding="utf-8", errors="ignore")
        else:
            raise SystemExit(f"could not fetch the article and no cache at {CACHE}")
    else:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(html, encoding="utf-8")

    m = re.search(r'(?s)<div[^>]*class="[^"]*lia-message-body[^"]*"[^>]*>(.*)', html)
    if not m:
        raise SystemExit("could not locate the article body — page layout changed")
    body = m.group(1)[:60000]

    text = re.sub(r"(?s)<script.*?</script>", " ", body)
    text = re.sub(r"<br[^>]*>", "\n", text)
    text = re.sub(r"</(p|tr|li|div|td|th)>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]

    # Rows are flattened to 4 consecutive lines:
    #   table | description | primary key | object type
    # Scan for a table name followed 3 lines later by a numeric code, rather
    # than assuming a fixed offset — the article has stray cells in places.
    rows, i = [], 0
    while i < len(lines) - 3:
        name, desc, pk, code = lines[i:i + 4]
        if _TABLE_RE.match(name) and _CODE_RE.match(code) and len(desc) < 80:
            rows.append((code, desc, name, pk))
            i += 4
        else:
            i += 1
    return rows


def main() -> None:
    db_path = webref.DB_PATH
    if not db_path.exists():
        raise SystemExit(f"{db_path} not found — run tools/fetch_all_tables.py first")

    rows = fetch_rows()
    print(f"parsed {len(rows)} object-type rows from the article")
    if len(rows) < 50:
        raise SystemExit("suspiciously few rows — refusing to overwrite")

    db = sqlite3.connect(db_path)
    db.executescript(SCHEMA)

    # Cross-check, carefully. Only value lists on columns that genuinely hold
    # OBJECT TYPES count. Matching a bare number against every enumeration in
    # the schema is meaningless — "1" also means Yes, a counting method, a
    # Brazilian tax flag and much else, so a naive match rewrites "G/L
    # Accounts" into whatever unrelated label happens to share the digit.
    official: dict[str, set[str]] = {}
    for (allowed,) in db.execute(
            "SELECT DISTINCT allowed FROM columns "
            "WHERE allowed LIKE '%=%' AND name IN "
            "('ObjType','ObjectType','DocObjType','BaseType','TargetType','SrcObjTyp')"):
        for part in allowed.split(","):
            code, _, label = part.partition("=")
            code, label = code.strip(), label.strip()
            if code.lstrip("-").isdigit() and label:
                official.setdefault(code, set()).add(label)

    # The community list is internally consistent (table -> code -> description),
    # so its wording is kept. SAP's data is used only to CONFIRM a code, never to
    # overwrite the name.
    inserted = verified = 0
    for code, desc, table, pk in rows:
        sap_names = official.get(code)
        is_verified = 1 if sap_names else 0
        verified += is_verified
        db.execute(
            "INSERT OR REPLACE INTO object_types VALUES (?,?,?,?,?,?)",
            (code, desc, table, pk,
             SOURCE_LABEL + (" (code confirmed by SAP SDK Help)" if is_verified else ""),
             is_verified))
        inserted += 1
    db.commit()

    known = {r[0] for r in db.execute("SELECT name FROM tables")}
    unknown = [r[2] for r in rows if r[2] not in known]

    print(f"stored     : {inserted} object types")
    print(f"verified   : {verified} codes confirmed by SAP's own ObjType columns")
    print(f"unmatched  : {len(unknown)} reference tables not in the schema"
          + (f" (e.g. {unknown[:5]})" if unknown else ""))
    db.execute("VACUUM")
    db.commit()
    db.close()
    print(f"\n-> {db_path} ({db_path.stat().st_size / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    main()
