"""Fetch every SAP B1 table definition into a single SQLite file.

    SkyBotVenv\\Scripts\\python.exe tools\\fetch_all_tables.py

Writes data/webref/schema.db with one row per table plus one row per column,
so SkyBot can answer both directions:
    forward  "what columns does OINV have?"
    reverse  "which tables have a CardCode column?"   <- new capability

Safe to interrupt: progress commits after every table and already-fetched
tables are skipped, so re-running resumes where it stopped.

Deliberately polite: sequential (never parallel), a delay between tables, and
exponential backoff on errors. erpref.com is a small site and this makes
thousands of requests to it.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app import webref  # noqa: E402

DB_PATH = webref.CACHE_DIR / "schema.db"
DELAY = 0.25          # seconds between tables — politeness, not performance
MAX_RETRIES = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS tables (
    name          TEXT PRIMARY KEY,
    description   TEXT,
    column_count  INTEGER,
    sources       TEXT,
    columns_json  TEXT,
    fetched_at    TEXT
);
CREATE TABLE IF NOT EXISTS columns (
    table_name  TEXT NOT NULL,
    name        TEXT NOT NULL,
    description TEXT,
    type        TEXT,
    length      TEXT,
    relation    TEXT,
    allowed     TEXT
);
CREATE INDEX IF NOT EXISTS idx_col_name  ON columns(name);
CREATE INDEX IF NOT EXISTS idx_col_table ON columns(table_name);
CREATE TABLE IF NOT EXISTS failures (
    name TEXT PRIMARY KEY, error TEXT, at TEXT
);
"""


class Fetcher:
    """Keeps one HTTP session so the erpref anti-forgery token is reused,
    which removes a request per table (~30 minutes over the full run)."""

    def __init__(self) -> None:
        self.client = httpx.Client(
            timeout=httpx.Timeout(20.0), follow_redirects=True,
            headers={"User-Agent": "SkyBot/1.0 (internal SAP B1 reference builder)"})
        self.token: str | None = None

    def close(self) -> None:
        self.client.close()

    def _refresh_token(self, table: str) -> None:
        r = self.client.get(f"{webref.ERPREF_BASE}/Table/Detail/{table}")
        m = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', r.text)
        self.token = m.group(1) if m else None

    def _sap(self, table: str) -> list[dict]:
        r = self.client.get(f"{webref.SAP_BASE}/{table}.html")
        if r.status_code != 200:
            return []
        cols = []
        for row in re.finditer(r"<tr[^>]*>(.*?)</tr>", r.text, re.S):
            cells = [webref._strip(c) for c in
                     re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.S)]
            if len(cells) < 3 or not re.fullmatch(r"[A-Za-z0-9_]{1,30}", cells[0] or "-"):
                continue
            # Each page also carries a header row and an index table. Both parse
            # as plausible columns, which would put a fake "Field" column in all
            # 2,844 tables and "PRIMARY" in nearly as many.
            if cells[0] == "Field" and cells[1] == "Description":
                continue                                   # column-table header
            if cells[0] == "Key" and cells[1] == "Unique":
                continue                                   # index-table header
            if cells[1] in ("Yes", "No") and len(cells) < 4:
                continue                                   # index definition row
            cols.append({"name": cells[0], "desc": cells[1], "type": cells[2],
                         "length": cells[3] if len(cells) > 3 else ""})
        return cols

    def _erpref(self, table: str, retry: bool = True) -> dict[str, dict]:
        if self.token is None:
            self._refresh_token(table)
        data = {"draw": "1", "start": "0", "length": "2000",
                "table": table, "search[value]": ""}
        if self.token:
            data["__RequestVerificationToken"] = self.token
        r = self.client.post(
            f"{webref.ERPREF_BASE}/Schema/GetTable", data=data,
            headers={"X-Requested-With": "XMLHttpRequest",
                     "Referer": f"{webref.ERPREF_BASE}/Table/Detail/{table}"})
        if r.status_code != 200 or not r.text.lstrip().startswith("{"):
            if retry:                      # token expired — get a fresh one once
                self._refresh_token(table)
                return self._erpref(table, retry=False)
            return {}
        extras = {}
        for row in r.json().get("data", []):
            name = webref._strip(row.get("field") or "")
            if name:
                extras[name] = {"relation": webref._strip(row.get("relation") or ""),
                                "allowed": (row.get("constraints") or "").strip()}
        return extras

    def fetch(self, table: str) -> dict:
        cols, extras, sources = [], {}, []
        try:
            cols = self._sap(table)
            if cols:
                sources.append("SAP B1 10.0 SDK Help")
        except Exception:
            pass
        try:
            extras = self._erpref(table)
            if extras:
                sources.append("erpref.com (B1 9.3)")
        except Exception:
            pass
        if not cols and extras:
            cols = [{"name": n, "desc": "", "type": "", "length": ""} for n in extras]
        for c in cols:
            extra = extras.get(c["name"], {})
            c["relation"] = extra.get("relation", "")
            c["allowed"] = extra.get("allowed", "")
        return {"columns": cols, "sources": sources}


def bar(done: int, total: int, ok: int, failed: int, started: float) -> str:
    frac = done / total if total else 1.0
    filled = int(frac * 28)
    elapsed = time.time() - started
    rate = done / elapsed if elapsed > 0 else 0
    eta = (total - done) / rate if rate > 0 else 0
    return (f"[{'#' * filled}{'.' * (28 - filled)}] {frac * 100:5.1f}%  "
            f"{done}/{total}  ok={ok} fail={failed}  "
            f"{rate * 60:.0f}/min  eta {int(eta // 3600)}h{int(eta % 3600 // 60):02d}m")


def table_descriptions() -> dict[str, str]:
    index = webref.CACHE_DIR / "_sdkhelp_index.html"
    if not index.exists():
        return {}
    html = index.read_text(encoding="utf-8", errors="ignore")
    return {m[0]: m[1].strip() for m in re.findall(
        r'href="([A-Za-z0-9_@]+)\.html?"[^>]*>[^<]*</a>\s*</h3>\s*<p>([^<]{3,120})</p>', html)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="stop after N tables (for testing)")
    args = ap.parse_args()

    webref.download_index()
    html = (webref.CACHE_DIR / "_sdkhelp_index.html").read_text(encoding="utf-8",
                                                               errors="ignore")
    all_tables = sorted(set(re.findall(
        r'<span class="badge table">[^<]+</span>\s*<h3><a href="([A-Za-z0-9_@]+)\.html?"',
        html)))
    descs = table_descriptions()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    done_already = {r[0] for r in db.execute("SELECT name FROM tables")}
    todo = [t for t in all_tables if t not in done_already]
    if args.limit:
        todo = todo[:args.limit]

    print(f"tables on site : {len(all_tables)}")
    print(f"already stored : {len(done_already)}")
    print(f"to fetch       : {len(todo)}", flush=True)
    if not todo:
        print("nothing to do")
        return

    fetcher = Fetcher()
    started = time.time()
    ok = failed = 0
    try:
        for i, table in enumerate(todo, 1):
            result = None
            for attempt in range(MAX_RETRIES):
                try:
                    result = fetcher.fetch(table)
                    break
                except Exception:
                    time.sleep(2 ** attempt)      # exponential backoff
            if result and result["columns"]:
                db.execute(
                    "INSERT OR REPLACE INTO tables VALUES (?,?,?,?,?,?)",
                    (table, descs.get(table, ""), len(result["columns"]),
                     ", ".join(result["sources"]), json.dumps(result["columns"],
                                                              ensure_ascii=False),
                     time.strftime("%Y-%m-%d %H:%M:%S")))
                db.execute("DELETE FROM columns WHERE table_name = ?", (table,))
                db.executemany(
                    "INSERT INTO columns VALUES (?,?,?,?,?,?,?)",
                    [(table, c["name"], c.get("desc", ""), c.get("type", ""),
                      str(c.get("length", "")), c.get("relation", ""),
                      c.get("allowed", "")) for c in result["columns"]])
                ok += 1
            else:
                db.execute("INSERT OR REPLACE INTO failures VALUES (?,?,?)",
                           (table, "no columns returned",
                            time.strftime("%Y-%m-%d %H:%M:%S")))
                failed += 1
            db.commit()                            # resumable after every table

            if i % 25 == 0 or i == len(todo):
                print(bar(i, len(todo), ok, failed, started), flush=True)
            time.sleep(DELAY)
    except KeyboardInterrupt:
        print("\ninterrupted — progress is saved, re-run to resume", flush=True)
    finally:
        fetcher.close()
        db.execute("VACUUM")
        db.commit()
        n_t = db.execute("SELECT COUNT(*) FROM tables").fetchone()[0]
        n_c = db.execute("SELECT COUNT(*) FROM columns").fetchone()[0]
        db.close()
        print(f"\nstored {n_t} tables / {n_c:,} columns  "
              f"-> {DB_PATH} ({DB_PATH.stat().st_size / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    main()
