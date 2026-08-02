"""Structure-aware chunking.

The previous approach cut every ~1400 characters regardless of content, which
routinely sliced SAP procedures in half — "3. Choose Add" could land in one
chunk and "4. Confirm the posting" in the next, so neither chunk answered the
question on its own.

This module splits text into semantic blocks (headings, list/step runs,
paragraphs) and only ever cuts *between* blocks, with three rules:

  * a run of numbered steps is never broken up;
  * a heading always travels with the content beneath it;
  * a chunk never ends mid-sentence.

Chunks also carry the heading they sit under, which gives retrieval and
reranking a useful extra signal.
"""

from __future__ import annotations

import re

TARGET_CHARS = 1400      # preferred chunk size
MAX_CHARS = 2400         # hard ceiling, even for an unbroken step run
MIN_CHARS = 120          # below this a chunk is not worth indexing

_LIST_RE = re.compile(r"^\s*(?:\d{1,2}[.)]|[a-zA-Z][.)]|[-*•·▪○●–])\s+\S")
_NUM_HEADING_RE = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+[A-Za-z]")
_SENTENCE_END_RE = re.compile(r"[.!?:;]['\"’”]?\s*$")


def _is_heading(line: str) -> bool:
    """Short, title-like line that introduces what follows."""
    s = line.strip()
    if not (3 <= len(s) <= 90) or not any(c.isalpha() for c in s):
        return False
    if _LIST_RE.match(s):
        return False
    if _NUM_HEADING_RE.match(s):
        return True
    if _SENTENCE_END_RE.search(s) and not s.endswith(":"):
        return False
    words = s.split()
    if len(words) > 12:
        return False
    letters = [c for c in s if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.6:
        return True                                   # ALL CAPS / SMALL CAPS
    capitalised = sum(1 for w in words if w[:1].isupper())
    return capitalised >= max(1, len(words) * 0.5)    # Title Case


def _classify(line: str) -> str:
    if not line.strip():
        return "blank"
    if _LIST_RE.match(line):
        return "list"
    if _is_heading(line):
        return "heading"
    return "text"


def split_blocks(text: str) -> list[tuple[str, str]]:
    """Group lines into (kind, text) blocks: heading / list / para."""
    blocks: list[tuple[str, str]] = []
    buf: list[str] = []
    buf_kind = "text"

    def flush() -> None:
        nonlocal buf, buf_kind
        joined = "\n".join(buf).strip()
        if joined:
            blocks.append((buf_kind, joined))
        buf = []

    for line in text.splitlines():
        kind = _classify(line)
        if kind == "blank":
            flush()
            continue
        if kind == "heading":
            flush()
            blocks.append(("heading", line.strip()))
            buf_kind = "text"
            continue
        # A list run stays one block; plain text accumulates into a paragraph.
        if buf and buf_kind != kind:
            flush()
        buf_kind = kind
        buf.append(line.rstrip())
    flush()
    return blocks


def _sentence_safe(text: str) -> str:
    """Trim a trailing half-sentence, if doing so keeps most of the text."""
    if _SENTENCE_END_RE.search(text):
        return text
    cut = max(text.rfind(". "), text.rfind("! "), text.rfind("? "),
              text.rfind(".\n"), text.rfind(":\n"))
    if cut > len(text) * 0.6:
        return text[:cut + 1]
    return text


def chunk_units(units: list[tuple[str, str]], source: str,
                category: str) -> list[dict]:
    """Turn extracted (unit_label, text) pairs into structure-aware chunks."""
    chunks: list[dict] = []
    buf: list[str] = []
    buf_len = 0
    buf_units: list[str] = []
    heading = ""          # nearest heading above the current buffer

    def flush(carry_heading: str = "") -> None:
        nonlocal buf, buf_len, buf_units
        body = "\n".join(buf).strip()
        if len(body) >= MIN_CHARS:
            body = _sentence_safe(body)
            text = f"{heading}\n{body}" if heading and not body.startswith(heading) else body
            chunk = {
                "text": text,
                "source": source,
                "unit": buf_units[0] if len(buf_units) == 1
                        else f"{buf_units[0]}–{buf_units[-1]}",
                "category": category,
            }
            if heading:
                chunk["heading"] = heading
            chunks.append(chunk)
        buf, buf_len, buf_units = [], 0, []
        if carry_heading:
            buf_units = [carry_heading]

    for unit_label, raw in units:
        for kind, block in split_blocks(raw):
            if kind == "heading":
                # A heading starts a new section: close the current chunk if it
                # already holds enough, then let the heading lead the next one.
                if buf_len >= TARGET_CHARS * 0.5:
                    flush(unit_label)
                heading = block
                if not buf_units or buf_units[-1] != unit_label:
                    buf_units.append(unit_label)
                continue

            # Would adding this block overflow? Cut here — between blocks.
            if buf and buf_len + len(block) > TARGET_CHARS:
                flush(unit_label)

            if not buf_units or buf_units[-1] != unit_label:
                buf_units.append(unit_label)
            buf.append(block)
            buf_len += len(block) + 1

            # A single block longer than the ceiling (a huge step run or a wall
            # of PDF text) still has to be divided — do it on line boundaries.
            while buf_len > MAX_CHARS:
                merged = "\n".join(buf)
                cut = merged.rfind("\n", 0, MAX_CHARS)
                if cut < MIN_CHARS:
                    cut = MAX_CHARS
                head, tail = merged[:cut], merged[cut:].strip()
                buf, buf_len = [head], len(head)
                flush(unit_label)
                buf, buf_len = ([tail], len(tail)) if tail else ([], 0)
    flush()
    return chunks
