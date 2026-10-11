"""
Triage rules — deterministic failure classification per C.9, R14.

Classification order (C.9):
  ENV_ISSUE            — AUT not reachable
  FLAKY                — handled in triage_node (re-run once)
  TEST_DRIFT           — element-not-found error + similar element exists in snapshot
  PRODUCT_BUG_CANDIDATE — assertion failure on loaded page
  UNKNOWN              — everything else
"""

import difflib
import logging
import urllib.request

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 0.6

# Patterns in pytest output that indicate an element could not be found.
# These come from Playwright's error messages in pytest output — NOT from executor.
_ELEMENT_NOT_FOUND_PATTERNS = [
    "locator.click",
    "locator.fill",
    "locator.select_option",
    "locator.press",
    "strict mode violation",
    "waiting for locator",
    "0 matches for role=",      # from executor's ResolveError (appears in block_reason / error)
    "ResolveError",             # only appears in block_reason, kept for safety
    "TimeoutError",             # Playwright timeout usually means element not found
    "Timeout 30000ms exceeded",
]

# Patterns that indicate an assertion failure on a normally-loaded page.
_ASSERTION_PATTERNS = [
    "AssertionError",
    "expect(page).to_have_url",
    "expect(page).to_have_title",
    "to_be_visible",
    "to_have_text",
    "to_contain_text",
    "to_have_value",
    "assert ",   # bare Python assert
]


def _base_url_reachable(base_url: str) -> bool:
    """Return True if the AUT base URL responds within 5 seconds."""
    try:
        req = urllib.request.Request(base_url, method="HEAD")
        with urllib.request.urlopen(req, timeout=5):
            return True
    except Exception:
        return False


def classify_failure(result, project, db) -> tuple[str, str]:
    """
    Classify a RunResult failure using deterministic rules.
    ENV_ISSUE is NOT checked here — triage_node checks it once before calling this.
    Returns (classification, raw_explanation).
    """
    error_text = (result.error or "").strip()

    # TEST_DRIFT: element-not-found with a similarly-named element in stored snapshots
    if _is_element_not_found(error_text):
        if _similar_element_exists(error_text, result, db):
            return (
                "TEST_DRIFT",
                "An element could not be found but a similarly-named element exists in "
                "the application snapshot. The UI may have changed since tests were generated.",
            )

    # PRODUCT_BUG_CANDIDATE: assertion failure on a normally-loaded page
    if _is_assertion_failure(error_text):
        return (
            "PRODUCT_BUG_CANDIDATE",
            "An assertion failed on a normally-loaded page. This may indicate a product bug.",
        )

    return "UNKNOWN", "The failure could not be classified by deterministic rules."


def _is_element_not_found(error_text: str) -> bool:
    lower = error_text.lower()
    return any(p.lower() in lower for p in _ELEMENT_NOT_FOUND_PATTERNS)


def _is_assertion_failure(error_text: str) -> bool:
    lower = error_text.lower()
    return any(p.lower() in lower for p in _ASSERTION_PATTERNS)


def _similar_element_exists(error_text: str, result, db) -> bool:
    """
    Check if a similarly-named element exists in stored page snapshots.
    Extracts the target name from Playwright / executor error messages and
    compares against every line in every stored snapshot using difflib.
    """
    import re

    # Try to extract element name from common error patterns:
    # "0 matches for role=button name='Place Order'"
    # "waiting for locator('button[name=\"Sign In\"]')"
    # "strict mode violation: locator('text=Add to cart')"
    failed_name: str | None = None
    for pattern in [
        r"name=['\"]([^'\"]+)['\"]",
        r"locator\(['\"]([^'\"]+)['\"]",
        r"text=([^\)\"']+)",
    ]:
        m = re.search(pattern, error_text)
        if m:
            failed_name = m.group(1).strip()
            break

    if not failed_name:
        return False

    from app.db.models import AppPage, Script, TestCase

    script = db.get(Script, result.script_id) if result.script_id else None
    if not script:
        return False
    tc = db.get(TestCase, script.test_case_id)
    if not tc:
        return False

    pages = db.query(AppPage).filter(AppPage.project_id == tc.project_id).all()

    for page in pages:
        for line in page.snapshot.split("\n"):
            line_stripped = line.strip()
            if not line_stripped:
                continue
            ratio = difflib.SequenceMatcher(
                None, failed_name.lower(), line_stripped.lower()
            ).ratio()
            if ratio >= SIMILARITY_THRESHOLD:
                logger.info(
                    "TEST_DRIFT: similar element found %r ~ %r (ratio=%.2f)",
                    failed_name, line_stripped, ratio,
                )
                return True

    return False


def explain_failure(result, tc, db, project_id: int) -> str:
    """
    Use LLM to write a brief, human-readable explanation.
    Called only for PRODUCT_BUG_CANDIDATE, UNKNOWN, TEST_DRIFT per R14.2.
    """
    from app.llm.client import LLMClient
    from app.llm.schemas import TriageExplanation
    from pathlib import Path
    import json

    prompt_path = Path(__file__).parent.parent / "prompts" / "triage_explain.md"
    system = prompt_path.read_text()

    tc_info: dict = {}
    if tc:
        tc_info = {
            "title": tc.title,
            "steps": json.loads(tc.steps),
            "expected": json.loads(tc.expected),
        }

    user = (
        f"<<<DATA_START>>>\n"
        f"Test case: {json.dumps(tc_info)}\n"
        f"Error: {result.error or 'None'}\n"
        f"Classification: {result.classification or 'UNKNOWN'}\n"
        f"<<<DATA_END>>>"
    )

    client = LLMClient(db=db)
    result_obj = client.call(
        task="triage_explain",
        system=system,
        user=user,
        schema=TriageExplanation,
        project_id=project_id,
    )
    return result_obj.explanation
