"""Text extraction for SkyBot corpus files.

Supported: PDF (pypdf), PPTX / DOCX (stdlib zipfile + XML parsing —
no lxml dependency needed; Office files are just zipped XML).
Returns a list of (unit_label, text) tuples, e.g. ("page 12", "..."),
("slide 3", "...").
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------- PDF

def extract_pdf(path: Path) -> list[tuple[str, str]]:
    from pypdf import PdfReader

    units: list[tuple[str, str]] = []
    reader = PdfReader(str(path))
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = _clean(page.extract_text() or "")
        except Exception:
            text = ""
        if len(text) > 40:  # skip blank / image-only pages
            units.append((f"page {i}", text))
    return units


# ---------------------------------------------------------------- PPTX

_SLIDE_RE = re.compile(r"ppt/slides/slide(\d+)\.xml$")
_NOTES_RE = re.compile(r"ppt/notesSlides/notesSlide(\d+)\.xml$")


def _xml_text(data: bytes) -> str:
    """Pull visible text runs out of Office XML (any namespace)."""
    parts: list[str] = []
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return ""
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "t" and elem.text:
            parts.append(elem.text)
        elif tag in ("br", "p") and parts and parts[-1] != "\n":
            parts.append("\n")
    return _clean("".join(parts))


def extract_pptx(path: Path) -> list[tuple[str, str]]:
    slides: dict[int, str] = {}
    notes: dict[int, str] = {}
    with zipfile.ZipFile(str(path)) as zf:
        for name in zf.namelist():
            m = _SLIDE_RE.search(name)
            if m:
                slides[int(m.group(1))] = _xml_text(zf.read(name))
                continue
            m = _NOTES_RE.search(name)
            if m:
                notes[int(m.group(1))] = _xml_text(zf.read(name))
    units: list[tuple[str, str]] = []
    for num in sorted(slides):
        text = slides[num]
        note = notes.get(num, "")
        # Speaker notes in SAP courseware carry most of the explanation.
        if note and note != text:
            text = f"{text}\n\n[Speaker notes] {note}" if text else note
        if len(text) > 30:
            units.append((f"slide {num}", text))
    return units


# ---------------------------------------------------------------- DOCX

def extract_docx(path: Path) -> list[tuple[str, str]]:
    with zipfile.ZipFile(str(path)) as zf:
        try:
            data = zf.read("word/document.xml")
        except KeyError:
            return []
    text = _xml_text(data)
    return [("document", text)] if len(text) > 30 else []


# ---------------------------------------------------------------- dispatch

EXTRACTORS = {
    ".pdf": extract_pdf,
    ".pptx": extract_pptx,
    ".docx": extract_docx,
}


def extract_file(path: Path) -> list[tuple[str, str]]:
    fn = EXTRACTORS.get(path.suffix.lower())
    if fn is None:
        return []
    try:
        return fn(path)
    except Exception as exc:  # corrupt file should not kill ingestion
        print(f"  [warn] failed to extract {path.name}: {exc}")
        return []
