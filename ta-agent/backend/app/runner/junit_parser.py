"""
JUnit XML parser — extracts test results per R13.
"""

import logging
import xml.etree.ElementTree as ET
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_junit_xml(xml_path: str) -> list[dict]:
    """
    Parse a JUnit XML file and return a list of test result dicts.
    Each dict has: name, outcome (PASSED|FAILED|ERROR|SKIPPED), duration_ms, error.
    """
    results = []
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        # Handle both <testsuites> and <testsuite> roots
        if root.tag == "testsuites":
            suites = root.findall("testsuite")
        else:
            suites = [root]

        for suite in suites:
            for tc in suite.findall("testcase"):
                name = tc.get("name", "unknown")
                classname = tc.get("classname", "")
                time_secs = float(tc.get("time", 0))
                duration_ms = int(time_secs * 1000)

                failure = tc.find("failure")
                error = tc.find("error")
                skipped = tc.find("skipped")

                if failure is not None:
                    outcome = "FAILED"
                    error_text = failure.get("message", "") + "\n" + (failure.text or "")
                elif error is not None:
                    outcome = "ERROR"
                    error_text = error.get("message", "") + "\n" + (error.text or "")
                elif skipped is not None:
                    outcome = "SKIPPED"
                    error_text = skipped.get("message", "")
                else:
                    outcome = "PASSED"
                    error_text = None

                results.append({
                    "name": name,
                    "classname": classname,
                    "outcome": outcome,
                    "duration_ms": duration_ms,
                    "error": error_text.strip() if error_text else None,
                })
    except Exception:
        logger.exception("Failed to parse JUnit XML: %s", xml_path)

    return results
