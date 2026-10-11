"""
Unit tests for app.ingest.parsers — parse_document for all file types.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import io
import pytest
from pathlib import Path

from app.ingest.parsers import parse_document


# ── TXT ───────────────────────────────────────────────────────────────────────

def test_txt_returns_single_section(tmp_path):
    f = tmp_path / "test.txt"
    f.write_text("plain text content here")
    result = parse_document(str(f))
    assert len(result) == 1
    assert result[0][0] is None          # no heading
    assert result[0][1] == "plain text content here"

def test_txt_empty_file(tmp_path):
    f = tmp_path / "empty.txt"
    f.write_text("")
    result = parse_document(str(f))
    # Either empty list or single tuple with empty string
    assert result == [] or result == [(None, "")]


# ── Markdown ──────────────────────────────────────────────────────────────────

def test_md_with_headings_splits_sections(tmp_path):
    content = """# Title

Intro text.

## Section One

Content of section one.

## Section Two

Content of section two.
"""
    f = tmp_path / "test.md"
    f.write_text(content)
    result = parse_document(str(f))
    sections = dict(result)
    assert "Section One" in sections
    assert "Section Two" in sections
    assert "Content of section one." in sections["Section One"]

def test_md_no_headings_single_section(tmp_path):
    f = tmp_path / "flat.md"
    f.write_text("Just a flat markdown file with no headings.")
    result = parse_document(str(f))
    assert len(result) == 1
    assert result[0][1] == "Just a flat markdown file with no headings."


# ── DOCX ──────────────────────────────────────────────────────────────────────

def test_docx_preserves_heading_structure(tmp_path):
    from docx import Document as DocxDocument
    doc = DocxDocument()
    doc.add_heading("Requirements", level=1)
    doc.add_paragraph("REQ-001: The system shall do X.")
    doc.add_heading("Design", level=2)
    doc.add_paragraph("The architecture is Y.")
    fpath = tmp_path / "test.docx"
    doc.save(str(fpath))

    result = parse_document(str(fpath))
    headings = [s for s, _ in result]
    assert "Requirements" in headings
    assert "Design" in headings

def test_docx_content_preserved(tmp_path):
    from docx import Document as DocxDocument
    doc = DocxDocument()
    doc.add_heading("Section A", level=1)
    doc.add_paragraph("Important requirement text.")
    fpath = tmp_path / "content.docx"
    doc.save(str(fpath))

    result = parse_document(str(fpath))
    all_text = " ".join(t for _, t in result)
    assert "Important requirement text." in all_text


# ── PDF ───────────────────────────────────────────────────────────────────────

def test_pdf_parses_without_error(tmp_path):
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    fpath = tmp_path / "test.pdf"
    with open(str(fpath), "wb") as f:
        writer.write(f)

    result = parse_document(str(fpath))
    assert isinstance(result, list)  # blank page has no extractable text

def test_pdf_with_text_returns_content(tmp_path):
    """Use reportlab if available, else skip."""
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas as rlcanvas
    fpath = tmp_path / "text.pdf"
    c = rlcanvas.Canvas(str(fpath))
    c.drawString(100, 700, "Hello PDF world")
    c.save()

    result = parse_document(str(fpath))
    all_text = " ".join(t for _, t in result)
    assert "Hello" in all_text


# ── Unsupported type ──────────────────────────────────────────────────────────

def test_unsupported_extension_raises(tmp_path):
    f = tmp_path / "data.csv"
    f.write_text("a,b,c")
    with pytest.raises(ValueError, match="Unsupported"):
        parse_document(str(f))
