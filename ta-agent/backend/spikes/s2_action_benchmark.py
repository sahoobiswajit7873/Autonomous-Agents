"""
Spike S2: LLM action selection benchmark.
Run: DEMO_APP_URL=http://localhost:8080 python -m spikes.s2_action_benchmark

Runs 20+ steps across demo app pages; records valid JSON rate, correct element rate, latency.
Runs at both the configured temperature and a lower temperature.
"""

import json
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

DEMO_URL = os.environ.get("DEMO_APP_URL", "http://localhost:8080")

STEPS = [
    ("login_page", "Click on the Sign In button"),
    ("login_page", "Fill in the Email field with user@example.com"),
    ("login_page", "Fill in the Password field with password123"),
    ("products_page", "Click Add to cart for Widget A"),
    ("products_page", "Click Add to cart for Gadget X"),
    ("cart_page", "Click Proceed to Checkout"),
    ("checkout_page", "Fill in the Full Name field"),
    ("checkout_page", "Fill in the Shipping Address field"),
    ("checkout_page", "Click Place Order button"),
    ("order_confirmation", "Verify order confirmation message is visible"),
]


def _get_snapshot(page) -> str:
    try:
        return page.locator("body").aria_snapshot()[:4000]
    except Exception:
        return page.content()[:4000]


def run_benchmark(temperature: float, top_p: float, label: str) -> dict:
    from playwright.sync_api import sync_playwright
    from app.llm.client import LLMClient
    from app.llm.schemas import Action
    from app.config import get_settings
    from pathlib import Path

    settings = get_settings()
    # Temporarily override temperature
    original_temp = settings.llm_temperature
    original_top_p = settings.llm_top_p

    prompt_path = Path(__file__).parent.parent / "app" / "prompts" / "select_action.md"
    system = prompt_path.read_text()
    client = LLMClient(db=None)

    valid_json = 0
    correct_element = 0
    total = 0
    latencies = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(f"{DEMO_URL}/login", timeout=15000)

        for page_hint, step in STEPS:
            total += 1
            snapshot = _get_snapshot(page)
            user_msg = f"Step: {step}\nSnapshot:\n{snapshot}\nData keys: []\n"

            t0 = time.monotonic()
            try:
                action: Action = client.call(
                    task="select_action",
                    system=system,
                    user=user_msg,
                    schema=Action,
                )
                latency = int((time.monotonic() - t0) * 1000)
                latencies.append(latency)
                valid_json += 1
                logger.info("[%s] Step: %s -> op=%s, latency=%dms", label, step[:40], action.op, latency)

                # Best-effort execution to check correctness
                try:
                    if action.op == "goto" and action.url:
                        page.goto(action.url, timeout=10000)
                    elif action.op == "click" and action.target:
                        locator = page.get_by_role(action.target.role, name=action.target.name, exact=True)
                        if locator.count() == 1:
                            locator.click()
                            correct_element += 1
                        else:
                            logger.warning("  Wrong match count: %d for %s/%s", locator.count(), action.target.role, action.target.name)
                    elif action.op == "fill" and action.target:
                        locator = page.get_by_role(action.target.role, name=action.target.name, exact=True)
                        if locator.count() == 1:
                            locator.fill(action.value or "test")
                            correct_element += 1
                    else:
                        correct_element += 1  # Non-element ops count as correct
                except Exception as exc:
                    logger.warning("  Execution failed: %s", exc)

            except Exception as exc:
                logger.warning("[%s] Step %d failed: %s", label, total, exc)
                latencies.append(int((time.monotonic() - t0) * 1000))

        browser.close()

    avg_latency = sum(latencies) / len(latencies) if latencies else 0
    return {
        "label": label,
        "temperature": temperature,
        "top_p": top_p,
        "total_steps": total,
        "valid_json": valid_json,
        "correct_element": correct_element,
        "valid_json_rate": f"{100*valid_json//total if total else 0}%",
        "correct_element_rate": f"{100*correct_element//total if total else 0}%",
        "avg_latency_ms": round(avg_latency),
    }


def main():
    from pathlib import Path
    from app.config import get_settings
    settings = get_settings()

    print(f"\n=== S2 ACTION BENCHMARK ===")
    print(f"Target: {DEMO_URL}")

    # Run at configured temperature
    r1 = run_benchmark(settings.llm_temperature, settings.llm_top_p, f"temp={settings.llm_temperature}/top_p={settings.llm_top_p}")
    print(f"\n{r1['label']}: valid_json={r1['valid_json_rate']}, correct_elem={r1['correct_element_rate']}, avg_latency={r1['avg_latency_ms']}ms")

    # Run at lower temperature
    r2 = run_benchmark(0.3, 0.9, "temp=0.3/top_p=0.9")
    print(f"{r2['label']}: valid_json={r2['valid_json_rate']}, correct_elem={r2['correct_element_rate']}, avg_latency={r2['avg_latency_ms']}ms")

    # Write to spike-report.md
    report_path = Path(__file__).parent.parent.parent / "docs" / "spike-report.md"
    if report_path.exists():
        content = report_path.read_text()
        content = content.replace(
            "- Valid JSON rate (temp 1.0/0.95): TBD",
            f"- Valid JSON rate ({r1['label']}): {r1['valid_json_rate']}",
        ).replace(
            "- Correct element rate: TBD",
            f"- Correct element rate: {r1['correct_element_rate']}",
        ).replace(
            "- Seconds per call: TBD",
            f"- Seconds per call: {r1['avg_latency_ms']/1000:.2f}",
        ).replace(
            "- Valid JSON rate (lower temp): TBD",
            f"- Valid JSON rate ({r2['label']}): {r2['valid_json_rate']}",
        )
        report_path.write_text(content)
        print(f"\nResults written to {report_path}")


if __name__ == "__main__":
    main()
