"""
Text chunker — splits sections into chunks within the V6-determined size limit.
Default: 800 characters with 100-character overlap.

The ordinal in each returned chunk is relative to the section (starts at 0).
The indexer assigns a doc-global ordinal when writing to SQLite/ChromaDB,
so duplicate per-section ordinals never reach the database.
"""

import logging

logger = logging.getLogger(__name__)

# Chunk parameters (tuned from V6 verification)
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100


def chunk_section(section: str | None, text: str, doc_id: int,
                  start_ordinal: int = 0) -> list[dict]:
    """
    Split *text* into overlapping fixed-size chunks.

    Args:
        section:        Heading / section title for this text block.
        text:           Raw section text to chunk.
        doc_id:         Document ID (used only for debug logging).
        start_ordinal:  First ordinal value to use.  Callers that process
                        multiple sections should pass the running total so
                        ordinals are globally unique within the document.

    Returns:
        list of dicts with keys: section, ordinal, text.
    """
    chunks: list[dict] = []
    start = 0
    ordinal = start_ordinal

    while start < len(text):
        end = start + CHUNK_SIZE
        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append({
                "section": section,
                "ordinal": ordinal,
                "text": chunk_text,
            })
            ordinal += 1
        start += CHUNK_SIZE - CHUNK_OVERLAP
        if start >= len(text):
            break

    logger.debug("Chunked doc %d section %r into %d chunks", doc_id, section, len(chunks))
    return chunks


def chunk_document(sections: list[tuple[str | None, str]], doc_id: int) -> list[dict]:
    """
    Chunk all sections of a document, assigning globally-unique ordinals.

    Args:
        sections:  Output of parse_document() — list of (section_title, text).
        doc_id:    Document ID.

    Returns:
        Flat list of chunk dicts with globally unique ordinal values.
    """
    all_chunks: list[dict] = []
    running_ordinal = 0
    for section_title, text in sections:
        new_chunks = chunk_section(section_title, text, doc_id,
                                   start_ordinal=running_ordinal)
        all_chunks.extend(new_chunks)
        running_ordinal += len(new_chunks)
    return all_chunks
