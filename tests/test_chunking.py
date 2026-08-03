"""Unit tests for structure-aware chunking — no server or index needed.

    SkyBotVenv\\Scripts\\python.exe tests\\test_chunking.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chunking import MAX_CHARS, chunk_units, split_blocks  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))
    if not ok:
        failures.append(name)


PROCEDURE = """Creating an Approval Template

Approval templates define who must approve a document and when.

1. Go to Administration > Approval Procedures > Approval Templates.
2. Enter a name for the template and select the originator users.
3. On the Documents tab, choose which document types the template applies to.
4. On the Terms tab, define the condition that triggers the approval.
5. Choose Update to save the template.

Once saved, the template becomes active immediately.
"""

HEADED = """Data Ownership Authorization

General authorizations permit a user to access documents created by other
users. Many companies want to restrict access on a need-to-know basis.

Setting Up Ownership

Ownership is granted through a user's relationship with the document owner.
"""


def main() -> None:
    # ---- block classification
    blocks = split_blocks(PROCEDURE)
    kinds = [k for k, _ in blocks]
    check("detects the heading", kinds and kinds[0] == "heading",
          f"first block: {blocks[0][1][:40]!r}")
    check("keeps the 5 numbered steps as ONE block",
          sum(1 for k, _ in blocks if k == "list") == 1,
          f"list blocks: {sum(1 for k, _ in blocks if k == 'list')}")

    steps = [t for k, t in blocks if k == "list"]
    check("no step is lost", steps and all(f"{i}." in steps[0] for i in range(1, 6)))

    # ---- chunking behaviour
    chunks = chunk_units([("page 1", PROCEDURE)], "test.pdf", "Test")
    check("short procedure stays in one chunk", len(chunks) == 1, f"{len(chunks)} chunks")
    check("chunk carries its heading",
          bool(chunks) and chunks[0].get("heading", "").startswith("Creating"),
          chunks[0].get("heading", "") if chunks else "")
    check("procedure is not split mid-way",
          bool(chunks) and all(f"{i}." in chunks[0]["text"] for i in range(1, 6)))

    # ---- headings switch sections
    multi = chunk_units([("page 1", HEADED)], "test.pdf", "Test")
    check("all chunks record a heading", all("heading" in c for c in multi),
          f"{sum('heading' in c for c in multi)}/{len(multi)}")

    # ---- long input still respects the ceiling
    long_units = [(f"page {i}", PROCEDURE) for i in range(1, 15)]
    many = chunk_units(long_units, "big.pdf", "Test")
    over = [c for c in many if len(c["text"]) > MAX_CHARS * 1.15]
    check("no chunk blows past the ceiling", not over,
          f"largest: {max((len(c['text']) for c in many), default=0)} chars")
    check("unit labels are recorded", all(c.get("unit") for c in many))

    ends_clean = sum(1 for c in many if re.search(r"[.!?:;)\]]\s*$", c["text"].strip()))
    check("most chunks end on a sentence boundary",
          ends_clean >= len(many) * 0.7, f"{ends_clean}/{len(many)}")

    # ---- empty / tiny input must not crash
    check("handles empty input", chunk_units([], "x.pdf", "T") == [])
    check("drops content below the minimum",
          chunk_units([("page 1", "too short")], "x.pdf", "T") == [])

    print("-" * 60)
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        sys.exit(1)
    print("all chunking tests passed")


if __name__ == "__main__":
    main()
