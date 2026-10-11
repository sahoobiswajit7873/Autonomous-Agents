"""
Spike S1: Requirement extraction from sample SRS.
Run: python -m spikes.s1_extraction

Compares extracted requirements against expected_requirements.json.
Records results in docs/spike-report.md (extraction section).
"""

import json
import logging
import os
import sys

# Allow running from backend/ directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    from app.ingest.parsers import parse_document
    from app.ingest.chunker import chunk_section
    from app.llm.client import LLMClient
    from app.llm.schemas import ExtractionResult
    from pathlib import Path
    import re

    srs_path = Path(__file__).parent.parent.parent / "demo_app" / "SRS_sample.md"
    if not srs_path.exists():
        logger.error("SRS not found at %s", srs_path)
        sys.exit(1)

    logger.info("Parsing %s", srs_path)
    sections = parse_document(str(srs_path))
    logger.info("Parsed %d sections", len(sections))

    chunks_data = []
    ordinal = 0
    for section_title, text in sections:
        from app.ingest.chunker import CHUNK_SIZE, CHUNK_OVERLAP
        start = 0
        while start < len(text):
            end = start + CHUNK_SIZE
            chunk_text = text[start:end].strip()
            if chunk_text:
                chunk_id = f"d0-c{ordinal}"
                chunks_data.append({
                    "id": chunk_id,
                    "doc_type": "SRS",
                    "section": section_title or "",
                    "text": chunk_text,
                })
                ordinal += 1
            start += CHUNK_SIZE - CHUNK_OVERLAP
            if start >= len(text):
                break

    logger.info("Created %d chunks", len(chunks_data))

    # Build chunk map for citation validation
    chunk_map = {c["id"]: c["text"] for c in chunks_data}

    # Load prompt
    prompt_path = Path(__file__).parent.parent / "app" / "prompts" / "extract_requirements.md"
    system = prompt_path.read_text()
    user = f"<<<DATA_START>>>\n{json.dumps(chunks_data, ensure_ascii=False)}\n<<<DATA_END>>>"

    logger.info("Calling LLM for extraction...")
    client = LLMClient(db=None)

    try:
        result: ExtractionResult = client.call(
            task="extract_requirements",
            system=system,
            user=user,
            schema=ExtractionResult,
        )
    except Exception as exc:
        logger.exception("LLM call failed: %s", exc)
        sys.exit(1)

    logger.info("Extracted %d requirements, %d clarifications", len(result.requirements), len(result.clarifications))

    # Validate citations
    valid_count = 0
    invalid_count = 0
    hallucinated = 0
    all_req_titles = []

    for req in result.requirements:
        all_req_titles.append(req.title)
        quote_valid = False
        for cid in req.source_chunk_ids:
            if cid in chunk_map:
                normalised_quote = re.sub(r"\s+", " ", req.source_quote).strip()
                normalised_chunk = re.sub(r"\s+", " ", chunk_map[cid]).strip()
                if normalised_quote in normalised_chunk:
                    quote_valid = True
                    break
        if quote_valid:
            valid_count += 1
        else:
            invalid_count += 1
            logger.warning("INVALID citation for: %s", req.title)

    # Load expected requirements if available
    expected_path = Path(__file__).parent / "expected_requirements.json"
    recall = "N/A (no expected_requirements.json)"
    if expected_path.exists():
        with open(expected_path) as f:
            expected = json.load(f)
        expected_set = set(r.lower() for r in expected)
        extracted_set = set(t.lower() for t in all_req_titles)
        matched = sum(1 for e in expected_set if any(e in x or x in e for x in extracted_set))
        recall = f"{matched}/{len(expected)} ({100*matched//len(expected) if expected else 0}%)"
        hallucinated = max(0, len(result.requirements) - len(expected))

    total = len(result.requirements)
    citation_validity = f"{valid_count}/{total} ({100*valid_count//total if total else 0}%)"

    print("\n=== S1 EXTRACTION RESULTS ===")
    print(f"Total requirements extracted: {total}")
    print(f"Citation validity rate: {citation_validity}")
    print(f"Requirement recall: {recall}")
    print(f"Hallucinated (excess) requirements: {hallucinated}")
    print(f"Clarifications generated: {len(result.clarifications)}")

    # Write to spike-report.md
    report_path = Path(__file__).parent.parent.parent / "docs" / "spike-report.md"
    if report_path.exists():
        content = report_path.read_text()
        content = content.replace(
            "- Requirement recall: TBD",
            f"- Requirement recall: {recall}",
        ).replace(
            "- Citation validity rate: TBD",
            f"- Citation validity rate: {citation_validity}",
        ).replace(
            "- Hallucinated requirements: TBD",
            f"- Hallucinated requirements: {hallucinated}",
        )
        report_path.write_text(content)
        print(f"\nResults written to {report_path}")


if __name__ == "__main__":
    main()
