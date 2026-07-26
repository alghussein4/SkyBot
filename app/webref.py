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
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_ROOT / "data" / "webref"

SAP_BASE = "https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp"
ERPREF_BASE = "https://erpref.com/BusinessOne9.3"

_TIMEOUT = httpx.Timeout(10.0)
_HEADERS = {"User-Agent": "SkyBot/1.0 (internal SAP B1 assistant; cached lookups)"}

_TAG_RE = re.compile(r"<[^>]+>")


def _strip(html: str) -> str:
    return _TAG_RE.sub("", html).replace("\xa0", " ").replace("&amp;", "&").strip()


# ------------------------------------------------------------ table name list

def known_tables() -> set[str]:
    """All official table/topic names, from the cached SDK Help index."""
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
    """Merged official reference for one table, cached on disk."""
    table = table.upper()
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
            bits = [c["name"]]
            if c["type"]:
                bits.append(f"({c['type']}{',' + str(c['length']) if c['length'] else ''})")
            if c["desc"]:
                bits.append(f"— {c['desc']}")
            if c["relation"]:
                bits.append(f"[FK → {c['relation']}]")
            if c["values"]:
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
