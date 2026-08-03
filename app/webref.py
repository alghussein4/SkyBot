"""Live external SAP B1 references, fetched on demand and cached locally.

Sources:
  1. Official SAP B1 10.0 SDK Help  — per-table pages (column name/desc/type)
     https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/<TABLE>.html
  2. erpref.com B1 9.3 schema       — adds FK relations and value constraints
     https://erpref.com/BusinessOne9.3/Table/Detail/<TABLE>  (+ GetTable JSON)

Every fetched table is cached in data/webref/<TABLE>.json, so each table is
downloaded once ever; afterwards lookups are instant and work offline.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_ROOT / "data" / "webref"

SAP_BASE = "https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp"
ERPREF_BASE = "https://erpref.com/BusinessOne9.3"

_TIMEOUT = httpx.Timeout(10.0)
_HEADERS = {"User-Agent": "SkyBot/1.0 (internal SAP B1 assistant; cached lookups)"}

_TAG_RE = re.compile(r"<[^>]+>")

# Complete offline schema: all 2,844 tables / 107,105 columns, built once by
# tools/fetch_all_tables.py and shipped with the project. Read-only here.
DB_PATH = CACHE_DIR / "schema.db"
_db_local = threading.local()

# The tables a consultant actually works in. Used only to rank reverse lookups:
# alphabetical order would answer "which tables have CardCode?" with obscure
# accumulator tables before OCRD.
COMMON_TABLES = {
    "OCRD", "OCRB", "OCPR", "OITM", "OITW", "OWHS", "OSLP", "OHEM", "OUSR",
    "OACT", "OCRN", "OCTG", "OJDT", "JDT1", "ORCT", "OVPM", "OBNK",
    "OQUT", "QUT1", "ORDR", "RDR1", "ODLN", "DLN1", "OINV", "INV1",
    "ORIN", "RIN1", "ORDN", "OPQT", "OPOR", "POR1", "OPDN", "PDN1",
    "OPCH", "PCH1", "ORPC", "OIGN", "IGN1", "OIGE", "IGE1", "OWTR", "WTR1",
    "OINM", "OSRI", "OSRN", "OBTN", "OBTQ", "OPLN", "ITM1", "OSPP",
}


def _db() -> "sqlite3.Connection | None":
    """Per-thread read-only connection, or None if the file is absent."""
    conn = getattr(_db_local, "conn", None)
    if conn is not None:
        return conn
    if not DB_PATH.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
    except Exception:
        return None
    _db_local.conn = conn
    return conn


def db_stats() -> dict:
    conn = _db()
    if conn is None:
        return {"available": False}
    return {"available": True,
            "tables": conn.execute("SELECT COUNT(*) FROM tables").fetchone()[0],
            "columns": conn.execute("SELECT COUNT(*) FROM columns").fetchone()[0]}


def find_tables_with_column(column: str, limit: int = 25) -> list[dict]:
    """Reverse lookup — which tables contain a column with this name?

    Only possible because every table was fetched: answering it needs the whole
    schema at once, not just the table someone happened to ask about.
    """
    conn = _db()
    if conn is None or not column.strip():
        return []
    rows = conn.execute(
        "SELECT c.table_name, c.description, c.type, t.description AS table_desc "
        "FROM columns c LEFT JOIN tables t ON t.name = c.table_name "
        "WHERE c.name = ? COLLATE NOCASE", (column.strip(),)).fetchall()

    def rank(row) -> tuple:
        name = row["table_name"]
        desc = (row["table_desc"] or "")
        return (
            0 if name in COMMON_TABLES else 1,   # the tables consultants use daily
            2 if name.startswith("A") else 0,    # "A" tables are history copies
            1 if "History" in desc else 0,
            0 if name.startswith("O") else 1,    # "O" tables are the objects
            len(name), name,
        )

    return [dict(r) for r in sorted(rows, key=rank)[:limit]]


def search_columns(term: str, limit: int = 25) -> list[dict]:
    """Find columns whose name or description mentions `term`."""
    conn = _db()
    if conn is None or len(term.strip()) < 3:
        return []
    like = f"%{term.strip()}%"
    rows = conn.execute(
        "SELECT table_name, name, description, type FROM columns "
        "WHERE name LIKE ? OR description LIKE ? "
        "ORDER BY LENGTH(description), table_name LIMIT ?",
        (like, like, limit)).fetchall()
    return [dict(r) for r in rows]


def _strip(html: str) -> str:
    return _TAG_RE.sub("", html).replace("\xa0", " ").replace("&amp;", "&").strip()


# ------------------------------------------------------------ table name list

def known_tables() -> set[str]:
    """All official table names — from the schema database when present."""
    conn = _db()
    if conn is not None:
        return {r[0] for r in conn.execute("SELECT name FROM tables")}
    cache = CACHE_DIR / "_tables.json"
    if cache.exists():
        return set(json.loads(cache.read_text(encoding="utf-8")))
    index = CACHE_DIR / "_sdkhelp_index.html"
    if not index.exists():
        return set()
    names = {m.group(1) for m in
             re.finditer(r'href="([A-Z][A-Za-z0-9_@]{2,29})\.html?"', index.read_text(encoding="utf-8", errors="ignore"))}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(sorted(names)), encoding="utf-8")
    return names


def download_index() -> bool:
    """Fetch and cache the SDK Help index (one-time; used by ingest too)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = CACHE_DIR / "_sdkhelp_index.html"
    if target.exists():
        return True
    try:
        r = httpx.get(f"{SAP_BASE}/index.html", timeout=httpx.Timeout(30.0),
                      headers=_HEADERS, follow_redirects=True)
        r.raise_for_status()
        target.write_text(r.text, encoding="utf-8")
        (CACHE_DIR / "_tables.json").unlink(missing_ok=True)  # rebuild name list
        return True
    except Exception:
        return False


# ------------------------------------------------------------ fetchers

def _fetch_sap(table: str) -> list[dict]:
    """Official SAP column list: [{name, desc, type, length}]."""
    r = httpx.get(f"{SAP_BASE}/{table}.html", timeout=_TIMEOUT,
                  headers=_HEADERS, follow_redirects=True)
    r.raise_for_status()
    cols = []
    for row in re.finditer(r"<tr[^>]*>(.*?)</tr>", r.text, re.S):
        cells = [_strip(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.S)]
        if len(cells) >= 3 and re.fullmatch(r"[A-Za-z0-9_]{1,30}", cells[0] or "-"):
            cols.append({"name": cells[0], "desc": cells[1],
                         "type": cells[2], "length": cells[3] if len(cells) > 3 else ""})
    return cols


def _fetch_erpref(table: str) -> dict[str, dict]:
    """erpref extras keyed by column: {relation, values}."""
    with httpx.Client(timeout=_TIMEOUT, headers=_HEADERS, follow_redirects=True) as client:
        page = client.get(f"{ERPREF_BASE}/Table/Detail/{table}")
        page.raise_for_status()
        m = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', page.text)
        data = {"draw": "1", "start": "0", "length": "1000",
                "table": table, "search[value]": ""}
        if m:
            data["__RequestVerificationToken"] = m.group(1)
        r = client.post(f"{ERPREF_BASE}/Schema/GetTable", data=data,
                        headers={"X-Requested-With": "XMLHttpRequest",
                                 "Referer": f"{ERPREF_BASE}/Table/Detail/{table}"})
        r.raise_for_status()
        payload = r.json()
    extras: dict[str, dict] = {}
    for row in payload.get("data", []):
        name = _strip(row.get("field") or "")
        if not name:
            continue
        extras[name] = {
            "relation": _strip(row.get("relation") or ""),
            "values": (row.get("constraints") or "").strip(),
        }
    return extras


# ------------------------------------------------------------ public API

def get_table_reference(table: str) -> dict | None:
    """Merged official reference for one table.

    Order: the bundled schema database (instant, offline, complete) -> the
    older per-table JSON cache -> a live fetch for anything still missing.
    """
    table = table.upper()

    conn = _db()
    if conn is not None:
        row = conn.execute(
            "SELECT columns_json, sources FROM tables WHERE name = ?",
            (table,)).fetchone()
        if row:
            columns = json.loads(row["columns_json"])
            # The bulk fetcher stores constraints as "allowed"; the rest of the
            # app expects "values". Normalise here so both sources agree.
            for c in columns:
                c.setdefault("values", c.pop("allowed", ""))
                c.setdefault("relation", "")
                c.setdefault("desc", "")
                c.setdefault("type", "")
                c.setdefault("length", "")
            return {"table": table, "columns": columns,
                    "sources": [s for s in (row["sources"] or "").split(", ") if s],
                    "sap_url": f"{SAP_BASE}/{table}.html",
                    "erpref_url": f"{ERPREF_BASE}/Table/Detail/{table}"}

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / f"{table}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    cols, extras, sources = [], {}, []
    try:
        cols = _fetch_sap(table)
        if cols:
            sources.append("SAP B1 10.0 SDK Help (help.sap.com)")
    except Exception:
        pass
    try:
        extras = _fetch_erpref(table)
        if extras:
            sources.append("erpref.com (B1 9.3 schema)")
    except Exception:
        pass
    if not cols and not extras:
        return None
    if not cols:  # erpref only
        cols = [{"name": n, "desc": "", "type": "", "length": ""} for n in extras]

    for c in cols:
        extra = extras.get(c["name"], {})
        c["relation"] = extra.get("relation", "")
        c["values"] = extra.get("values", "")

    ref = {"table": table, "columns": cols, "sources": sources,
           "sap_url": f"{SAP_BASE}/{table}.html",
           "erpref_url": f"{ERPREF_BASE}/Table/Detail/{table}"}
    cache.write_text(json.dumps(ref, ensure_ascii=False), encoding="utf-8")
    return ref


def detect_tables(question: str, extra_candidates: list[str] = ()) -> list[str]:
    """B1 table names explicitly mentioned in the question, plus candidates
    implied by the curated keyword map (passed in from sap_schema)."""
    known = known_tables()
    found: list[str] = []
    for tok in re.findall(r"[A-Za-z@][A-Za-z0-9@]{2,10}", question):
        up = tok.upper()
        if up in known and up not in found and len(up) >= 4:
            found.append(up)
    for cand in extra_candidates:
        if cand.upper() not in found:
            found.append(cand.upper())
    return found


def _pick_columns(ref: dict, question: str, limit: int = 60) -> list[dict]:
    """Keep the prompt sane for 400-column tables: question-relevant columns
    first, then the leading (most important) columns."""
    cols = ref["columns"]
    if len(cols) <= limit:
        return cols
    q_terms = {t for t in re.findall(r"[a-z]{3,}", question.lower())}
    scored = []
    for i, c in enumerate(cols):
        hay = (c["name"] + " " + c["desc"]).lower()
        rel = sum(1 for t in q_terms if t in hay)
        scored.append((rel, -i, c))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    picked = {id(c) for _, _, c in scored[:limit // 2]}
    result = [c for c in cols[:limit // 2]]           # leading columns
    result += [c for _, _, c in scored[:limit // 2]   # question-relevant
               if id(c) not in {id(x) for x in result}]
    return result[:limit]


def object_type(code: str) -> dict | None:
    """What is object type 17? -> Sales Order (ORDR)."""
    conn = _db()
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT code, name, table_name, primary_key, source, verified "
            "FROM object_types WHERE code = ?", (str(code).strip(),)).fetchone()
    except sqlite3.Error:
        return None                      # table absent on older databases
    return dict(row) if row else None


def object_type_for(term: str, limit: int = 6) -> list[dict]:
    """Reverse: 'sales order' or 'ORDR' -> object type 17."""
    conn = _db()
    if conn is None or len(term.strip()) < 2:
        return []
    like = f"%{term.strip()}%"
    try:
        rows = conn.execute(
            "SELECT code, name, table_name, primary_key, verified FROM object_types "
            "WHERE name LIKE ? OR table_name = ? COLLATE NOCASE "
            "ORDER BY verified DESC, LENGTH(name) LIMIT ?",
            (like, term.strip(), limit)).fetchall()
    except sqlite3.Error:
        return []
    return [dict(r) for r in rows]


_OBJTYPE_Q_RE = re.compile(
    r"\bobject\s*type\b|\bobjtype\b|\bdoc(?:ument)?\s*type\s*(?:code|number)\b", re.I)


def object_type_context(question: str) -> tuple[str, list[dict]]:
    """Answer 'what is object type 17?' / 'object type for a sales order?'."""
    if _db() is None or not _OBJTYPE_Q_RE.search(question):
        return "", []

    hits: list[dict] = []
    for code in re.findall(r"\b\d{1,10}\b", question):
        found = object_type(code)
        if found:
            hits.append(found)
    if not hits:
        # No number given — try the words after "object type for a …"
        m = re.search(r"(?:object\s*type|objtype)\s*(?:code\s*)?(?:for|of)?\s*"
                      r"(?:an?\s+|the\s+)?([A-Za-z/ ]{3,30})", question, re.I)
        if m:
            hits = object_type_for(m.group(1).strip())

    if not hits:
        return "", []

    lines = ["SAP B1 OBJECT TYPES (numeric codes used in ObjType columns):"]
    for h in hits:
        note = "" if h.get("verified") else "  [community-sourced, unconfirmed]"
        lines.append(f"  {h['code']} = {h['name']}  (table {h['table_name']},"
                     f" key {h['primary_key']}){note}")
    return "\n".join(lines), hits


_REVERSE_Q_RE = re.compile(
    r"\b(which|what)\s+tables?\b|\bwhere\s+(is|are|do|does|can)\b|"
    r"\btables?\s+(contain|have|store|with)\b|\bstored\s+in\b", re.I)


def column_lookup_context(question: str, limit: int = 12) -> tuple[str, list[dict]]:
    """Answer 'which table holds column X' by searching all 107,105 columns.

    Only possible with the complete schema present; returns ("", []) otherwise.
    """
    if _db() is None or not _REVERSE_Q_RE.search(question):
        return "", []

    # Candidate column names, most specific first: exact-case identifiers the
    # user typed, then any word long enough to be a column name.
    seen, hits = set(), []
    candidates = re.findall(r"\b[A-Z][A-Za-z]{2,}[A-Za-z0-9]*\b", question)
    candidates += [w for w in re.findall(r"\b[A-Za-z]{4,}\b", question)]
    for cand in candidates:
        if cand.lower() in seen:
            continue
        seen.add(cand.lower())
        found = find_tables_with_column(cand, limit=limit)
        if found:
            hits = found
            column = cand
            break
    else:
        return "", []

    lines = [f"COLUMN LOOKUP — tables containing a column named "
             f"\"{column}\" ({len(hits)} shown, from the complete SAP B1 schema):"]
    for h in hits:
        desc = h.get("description") or ""
        tbl = h.get("table_desc") or ""
        lines.append(f"  {h['table_name']}"
                     + (f" ({tbl})" if tbl else "")
                     + (f" — {column}: {desc}" if desc else ""))
    return "\n".join(lines), hits


def webref_context(question: str, tables: list[str],
                   max_tables: int = 3) -> tuple[str, list[dict]]:
    """(prompt block, [{table, sap_url, erpref_url, cols}]) for detected tables."""
    blocks, used = [], []
    for table in tables[:max_tables]:
        ref = get_table_reference(table)
        if not ref:
            continue
        lines = [f"OFFICIAL SCHEMA — {table} ({len(ref['columns'])} columns; "
                 f"source: {', '.join(ref['sources'])}):"]
        for c in _pick_columns(ref, question):
            bits = [c.get("name", "")]
            if c.get("type"):
                bits.append(f"({c['type']}{',' + str(c['length']) if c.get('length') else ''})")
            if c.get("desc"):
                bits.append(f"— {c['desc']}")
            if c.get("relation"):
                bits.append(f"[FK → {c['relation']}]")
            if c.get("values"):
                bits.append(f"[values: {c['values']}]")
            lines.append("  " + " ".join(bits))
        blocks.append("\n".join(lines))
        used.append({"table": table, "cols": len(ref["columns"]),
                     "sap_url": ref["sap_url"], "erpref_url": ref["erpref_url"]})
    return "\n\n".join(blocks), used


# ------------------------------------------------------------ ingest helper

def toc_chunks() -> list[dict]:
    """Chunks from the SDK Help index (table lists per module + services/classes)
    so 'which table stores X?' questions retrieve official answers."""
    index = CACHE_DIR / "_sdkhelp_index.html"
    if not index.exists() and not download_index():
        return []
    html = index.read_text(encoding="utf-8", errors="ignore")
    # api-cards like: <h3><a href="OINV.html">OINV</a></h3> <p>Table: A/R Invoice</p>
    pairs = re.findall(
        r'href="([A-Z][A-Za-z0-9_@]{2,29})\.html?"[^>]*>[^<]*</a>\s*</h3>\s*<p>([^<]{3,90})</p>',
        html)
    chunks, buf = [], []
    for name, desc in pairs:
        buf.append(f"{name}: {desc.strip()}")
        if len(buf) == 40:
            chunks.append({
                "text": "SAP B1 10.0 official table reference — table names and "
                        "descriptions:\n" + "\n".join(buf),
                "source": "SAP SDK Help (help.sap.com, B1 10.0)",
                "unit": f"tables {buf[0].split(':')[0]}–{buf[-1].split(':')[0]}",
                "category": "SAP Official Reference",
            })
            buf = []
    if buf:
        chunks.append({
            "text": "SAP B1 10.0 official table reference — table names and "
                    "descriptions:\n" + "\n".join(buf),
            "source": "SAP SDK Help (help.sap.com, B1 10.0)",
            "unit": f"tables {buf[0].split(':')[0]}–{buf[-1].split(':')[0]}",
            "category": "SAP Official Reference",
        })
    return chunks
