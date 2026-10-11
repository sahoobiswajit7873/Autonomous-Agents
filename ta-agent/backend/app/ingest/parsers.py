"""
Document parsers for PDF, DOCX, MD, TXT files per R4 and V8.
Returns list of (section_title, text) tuples.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_document(path: str) -> list[tuple[str | None, str]]:
    """
    Parse a document file and return a list of (section, text) tuples.
    Raises ValueError if the file type is unsupported.
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path)
    elif suffix == ".docx":
        return _parse_docx(path)
    elif suffix in (".md", ".txt"):
        return _parse_text(path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


def _parse_pdf(path: str) -> list[tuple[str | None, str]]:
    """Parse PDF using pypdf. Returns sections as best-effort heading splits."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportError("pypdf is required for PDF parsing")

    reader = PdfReader(path)
    sections: list[tuple[str | None, str]] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            sections.append((None, text.strip()))
    logger.info("Parsed PDF %s: %d pages", path, len(sections))
    return sections


def _parse_docx(path: str) -> list[tuple[str | None, str]]:
    """Parse DOCX preserving heading structure."""
    try:
        from docx import Document
    except ImportError:
        raise ImportError("python-docx is required for DOCX parsing")

    doc = Document(path)
    sections: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    current_paragraphs: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if para.style.name.startswith("Heading"):
            # Save previous section
            if current_paragraphs:
                sections.append((current_heading, "\n".join(current_paragraphs)))
            current_heading = text
            current_paragraphs = []
        else:
            current_paragraphs.append(text)

    if current_paragraphs:
        sections.append((current_heading, "\n".join(current_paragraphs)))

    logger.info("Parsed DOCX %s: %d sections", path, len(sections))
    return sections


def _parse_text(path: str) -> list[tuple[str | None, str]]:
    """
    Parse Markdown or plain text.
    Splits on ## headings for Markdown; treats the whole file as one section for TXT.
    """
    with open(path, encoding="utf-8") as f:
        content = f.read()

    suffix = Path(path).suffix.lower()
    if suffix == ".md":
        return _split_markdown(content)
    else:
        return [(None, content.strip())]


def _split_markdown(content: str) -> list[tuple[str | None, str]]:
    """Split markdown by headings (## or ###)."""
    import re
    parts = re.split(r"^(#{1,3} .+)$", content, flags=re.MULTILINE)
    sections: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    current_text: list[str] = []

    for part in parts:
        part = part.strip()
        if not part:
            continue
        if re.match(r"^#{1,3} ", part):
            if current_text:
                sections.append((current_heading, "\n".join(current_text)))
                current_text = []
            current_heading = part.lstrip("#").strip()
        else:
            current_text.append(part)

    if current_text:
        sections.append((current_heading, "\n".join(current_text)))

    return sections
