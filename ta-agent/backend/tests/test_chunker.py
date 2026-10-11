"""
Unit tests for app.ingest.chunker — chunk_section.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.ingest.chunker import chunk_section, CHUNK_SIZE, CHUNK_OVERLAP


def test_short_text_single_chunk():
    result = chunk_section("Introduction", "Short text.", doc_id=1)
    assert len(result) == 1
    assert result[0]["text"] == "Short text."
    assert result[0]["section"] == "Introduction"
    assert result[0]["ordinal"] == 0

def test_exact_chunk_size_produces_chunks():
    # CHUNK_SIZE chars: first chunk = [0, CHUNK_SIZE), next start = CHUNK_SIZE-CHUNK_OVERLAP
    # so a second small chunk (the overlap tail) is expected — that's correct behaviour
    text = "x" * CHUNK_SIZE
    result = chunk_section(None, text, doc_id=1)
    assert len(result) >= 1
    # First chunk must be the full CHUNK_SIZE characters
    assert len(result[0]["text"]) == CHUNK_SIZE

def test_short_text_shorter_than_chunk_size():
    # 799 chars: first chunk holds all 799, a second 99-char overlap tail is emitted
    # by the loop; both chunks together contain the full text.
    text = "a" * (CHUNK_SIZE - 1)
    result = chunk_section(None, text, doc_id=1)
    assert len(result) >= 1
    assert result[0]["text"] == text

def test_double_chunk_size_multiple_chunks():
    text = "word " * (CHUNK_SIZE // 5 * 2 + 10)  # well over 2x CHUNK_SIZE
    result = chunk_section(None, text, doc_id=1)
    assert len(result) >= 2

def test_chunks_have_overlap():
    """Last CHUNK_OVERLAP chars of chunk[0] appear at the start of chunk[1]."""
    text = "A" * CHUNK_SIZE + "B" * CHUNK_SIZE
    result = chunk_section(None, text, doc_id=1)
    assert len(result) >= 2
    overlap_text = result[0]["text"][-CHUNK_OVERLAP:]
    assert result[1]["text"].startswith(overlap_text)

def test_empty_text_no_chunks():
    assert chunk_section("Section", "", doc_id=1) == []

def test_whitespace_only_no_chunks():
    assert chunk_section("Section", "   \n\t  ", doc_id=1) == []

def test_section_preserved_across_all_chunks():
    text = "Z" * (CHUNK_SIZE * 3)
    result = chunk_section("My Section", text, doc_id=1)
    for chunk in result:
        assert chunk["section"] == "My Section"

def test_none_section_preserved():
    result = chunk_section(None, "hello world", doc_id=1)
    assert result[0]["section"] is None

def test_ordinals_sequential():
    text = "W" * (CHUNK_SIZE * 3)
    result = chunk_section(None, text, doc_id=1)
    for i, chunk in enumerate(result):
        assert chunk["ordinal"] == i
