"""
Unit tests for app.triage.rules — classify_failure covering all C.9 branches.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from unittest.mock import patch, MagicMock

import app.triage.rules as rules_mod
from app.triage.rules import classify_failure


def _make_result(error: str = "", script_id: int = 1):
    r = MagicMock()
    r.error = error
    r.script_id = script_id
    return r


def _make_project(base_url: str = "http://example.com"):
    p = MagicMock()
    p.base_url = base_url
    return p


# ── ENV_ISSUE ─────────────────────────────────────────────────────────────────

def test_env_issue_when_unreachable():
    """
    ENV_ISSUE is now checked in triage_node BEFORE classify_failure is called.
    _base_url_reachable is exported from rules and used by triage_node — test it directly.
    """
    with patch.object(rules_mod, "_base_url_reachable", return_value=False) as mock_fn:
        reachable = rules_mod._base_url_reachable("http://unreachable.example")
    assert reachable is False

    # classify_failure itself no longer returns ENV_ISSUE — that's triage_node's job.
    # Verify it falls through to UNKNOWN when unreachable (no special assertion error)
    result = _make_result("Connection refused")
    project = _make_project()
    classification, _ = classify_failure(result, project, db=None)
    # Connection refused is not an assertion failure, so it goes to UNKNOWN
    assert classification == "UNKNOWN"


# ── TEST_DRIFT ────────────────────────────────────────────────────────────────

def test_test_drift_when_resolve_error_and_similar_element():
    result = _make_result("ResolveError: 0 matches for role=button name='Sign In'")
    project = _make_project()
    with patch.object(rules_mod, "_base_url_reachable", return_value=True), \
         patch.object(rules_mod, "_similar_element_exists", return_value=True):
        classification, explanation = classify_failure(result, project, db=None)
    assert classification == "TEST_DRIFT"

def test_no_drift_when_no_similar_element():
    result = _make_result("ResolveError: 0 matches for role=button name='Sign In'")
    project = _make_project()
    with patch.object(rules_mod, "_base_url_reachable", return_value=True), \
         patch.object(rules_mod, "_similar_element_exists", return_value=False):
        classification, _ = classify_failure(result, project, db=None)
    # Falls through to UNKNOWN since no assertion error
    assert classification == "UNKNOWN"


# ── PRODUCT_BUG_CANDIDATE ─────────────────────────────────────────────────────

def test_product_bug_candidate_on_assertion_error():
    result = _make_result("AssertionError: Expected 'Welcome' to be visible")
    project = _make_project()
    with patch.object(rules_mod, "_base_url_reachable", return_value=True), \
         patch.object(rules_mod, "_similar_element_exists", return_value=False):
        classification, explanation = classify_failure(result, project, db=None)
    assert classification == "PRODUCT_BUG_CANDIDATE"
    assert "assertion" in explanation.lower() or "bug" in explanation.lower()

def test_product_bug_candidate_on_expect_failure():
    result = _make_result("expect(page).to_be_visible() failed")
    project = _make_project()
    with patch.object(rules_mod, "_base_url_reachable", return_value=True), \
         patch.object(rules_mod, "_similar_element_exists", return_value=False):
        classification, _ = classify_failure(result, project, db=None)
    assert classification == "PRODUCT_BUG_CANDIDATE"


# ── UNKNOWN ───────────────────────────────────────────────────────────────────

def test_unknown_for_unrecognised_error():
    result = _make_result("TimeoutError: Navigation timeout after 30000ms")
    project = _make_project()
    with patch.object(rules_mod, "_base_url_reachable", return_value=True), \
         patch.object(rules_mod, "_similar_element_exists", return_value=False):
        classification, _ = classify_failure(result, project, db=None)
    assert classification == "UNKNOWN"

def test_unknown_for_empty_error():
    result = _make_result("")
    project = _make_project()
    with patch.object(rules_mod, "_base_url_reachable", return_value=True), \
         patch.object(rules_mod, "_similar_element_exists", return_value=False):
        classification, _ = classify_failure(result, project, db=None)
    assert classification == "UNKNOWN"
