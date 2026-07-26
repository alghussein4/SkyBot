"""SkyBot knowledge-base contributions.

The place where senior consultants write their experience directly into the
assistant: each entry is a small markdown file in data/knowledge/ with a
simple frontmatter header. Entries are chunked and indexed immediately on
save, and re-ingestion picks them up too (so they are never lost).
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = PROJECT_ROOT / "data" / "knowledge"

CATEGORY = "Expert Knowledge"          # retrieval gives this category a boost
CATEGORIES = ["SQL & Reporting", "GUI & Workflows", "Accounting & Finance",
              "BI & Power BI", "Crystal Reports", "Implementation & Support",
              "General Tips"]

CHUNK_CHARS = 1400
OVERLAP = 150


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:50] or "entry"


def save_entry(title: str, content: str, topic: str = "General Tips",
               author: str = "") -> Path:
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = KNOWLEDGE_DIR / f"kb-{now:%Y%m%d-%H%M%S}-{_slug(title)}.md"
    body = (f"---\n"
            f"title: {title.strip()}\n"
            f"topic: {topic.strip()}\n"
            f"author: {author.strip() or 'anonymous'}\n"
            f"created: {now:%Y-%m-%d %H:%M}\n"
            f"---\n\n{content.strip()}\n")
    path.write_text(body, encoding="utf-8")
    return path


def _parse(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    meta = {"title": path.stem, "topic": "General Tips",
            "author": "anonymous", "created": ""}
    body = raw
    m = re.match(r"^---\n(.*?)\n---\n", raw, re.S)
    if m:
        body = raw[m.end():]
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                if k.strip() in meta:
                    meta[k.strip()] = v.strip()
    meta["content"] = body.strip()
    meta["file"] = path.name
    return meta


def list_entries() -> list[dict]:
    if not KNOWLEDGE_DIR.exists():
        return []
    entries = [_parse(p) for p in sorted(KNOWLEDGE_DIR.glob("kb-*.md"), reverse=True)]
    for e in entries:
        e["chars"] = len(e["content"])
        e["preview"] = e["content"][:180]
        del e["content"]
    return entries


def delete_entry(filename: str) -> bool:
    # Prevent path traversal: only bare kb-*.md names inside the knowledge dir.
    if not re.fullmatch(r"kb-[A-Za-z0-9\-]+\.md", filename):
        return False
    path = KNOWLEDGE_DIR / filename
    if path.exists():
        path.unlink()
        return True
    return False


def _chunk(text: str) -> list[str]:
    if len(text) <= CHUNK_CHARS:
        return [text]
    parts, start = [], 0
    while start < len(text):
        parts.append(text[start:start + CHUNK_CHARS])
        start += CHUNK_CHARS - OVERLAP
    return parts


def entry_chunks(path: Path) -> list[dict]:
    """Chunks for one knowledge file, in the same shape the retriever uses."""
    meta = _parse(path)
    header = f"{meta['title']} ({meta['topic']}) — expert note by {meta['author']}"
    return [{
        "text": f"{header}\n{part}",
        "source": f"Knowledge Base\\{meta['file']}",
        "unit": meta["title"],
        "category": CATEGORY,
    } for part in _chunk(meta["content"]) if len(part.strip()) > 20]


def all_chunks() -> list[dict]:
    if not KNOWLEDGE_DIR.exists():
        return []
    chunks: list[dict] = []
    for path in sorted(KNOWLEDGE_DIR.glob("kb-*.md")):
        chunks.extend(entry_chunks(path))
    return chunks
