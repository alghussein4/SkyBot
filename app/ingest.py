"""SkyBot ingestion: scan the docs folder, extract text, chunk, build the index.

Usage (from X:\\SkyBot):
    SkyBotVenv\\Scripts\\python.exe -m app.ingest
Optionally set SKYBOT_DOCS_DIR to override the default corpus path.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.extractors import EXTRACTORS, extract_file  # noqa: E402
from app.retriever import Retriever  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = Path(os.environ.get("SKYBOT_DOCS_DIR", r"X:\SkyTech"))
INDEX_DIR = PROJECT_ROOT / "data" / "index"

CHUNK_CHARS = 1400
OVERLAP_CHARS = 200


def categorize(relpath: str) -> str:
    p = relpath.lower()
    if "tb1000" in p:
        return "SAP B1 Logistics (TB1000)"
    if "tb1100" in p:
        return "SAP B1 Accounting (TB1100)"
    if "tb1200" in p:
        return "SAP B1 Implementation (TB1200)"
    if "customization" in p:
        return "SAP B1 Customization Tools"
    if "crystal" in p:
        return "Crystal Reports"
    if "power bi" in p:
        return "Power BI"
    if "polices" in p or "policies" in p:
        return "BI Policies & Procedures"
    if "zoho" in p:
        return "Zoho"
    return "General"


def chunk_units(units: list[tuple[str, str]], source: str, category: str) -> list[dict]:
    """Merge extracted units (pages/slides) into overlapping ~CHUNK_CHARS chunks."""
    chunks: list[dict] = []
    buf = ""
    buf_units: list[str] = []

    def flush() -> None:
        nonlocal buf, buf_units
        text = buf.strip()
        if len(text) > 80:
            chunks.append({
                "text": text,
                "source": source,
                "unit": buf_units[0] if len(buf_units) == 1
                        else f"{buf_units[0]}–{buf_units[-1]}",
                "category": category,
            })
        buf, buf_units = "", []

    for unit_label, text in units:
        # Slides are natural chunks; long PDF pages get split below.
        if buf and len(buf) + len(text) > CHUNK_CHARS:
            tail = buf[-OVERLAP_CHARS:]
            flush()
            buf = tail + "\n"
            buf_units = [unit_label]
        if not buf_units or buf_units[-1] != unit_label:
            buf_units.append(unit_label)
        buf += text + "\n"
        # Very long single units: split hard.
        while len(buf) > CHUNK_CHARS * 1.6:
            head, buf_rest = buf[:CHUNK_CHARS], buf[CHUNK_CHARS - OVERLAP_CHARS:]
            saved_units = list(buf_units)
            buf = head
            flush()
            buf = buf_rest
            buf_units = saved_units[-1:]
    flush()
    return chunks


def main() -> None:
    if not DOCS_DIR.exists():
        print(f"Docs dir not found: {DOCS_DIR}")
        sys.exit(1)

    t0 = time.time()
    all_chunks: list[dict] = []
    files = [p for p in DOCS_DIR.rglob("*") if p.suffix.lower() in EXTRACTORS]
    print(f"Scanning {DOCS_DIR} — {len(files)} extractable files "
          f"({', '.join(sorted(EXTRACTORS))})\n")

    for i, path in enumerate(sorted(files), 1):
        rel = str(path.relative_to(DOCS_DIR))
        units = extract_file(path)
        chunks = chunk_units(units, source=rel, category=categorize(rel))
        all_chunks.extend(chunks)
        print(f"[{i:>3}/{len(files)}] {len(chunks):>4} chunks  {rel}")

    # Official SAP SDK Help table index (downloaded once, cached).
    from app import webref
    toc = webref.toc_chunks()
    if toc:
        all_chunks.extend(toc)
        print(f"\n+ {len(toc)} chunks from the official SAP B1 10.0 table index")

    # Expert knowledge-base entries (data/knowledge) are part of every index build.
    from app import knowledge
    kb_chunks = knowledge.all_chunks()
    if kb_chunks:
        all_chunks.extend(kb_chunks)
        print(f"\n+ {len(kb_chunks)} chunks from {len(knowledge.list_entries())} "
              f"expert knowledge entries")

    print(f"\nTotal chunks: {len(all_chunks)}")
    retriever = Retriever(INDEX_DIR)
    retriever.build(all_chunks)
    retriever.save()
    print(f"Index written to {INDEX_DIR}  ({time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
