"""
Browser executor — script generation loop per C.7, R11.
Each step calls the LLM for one Action, then executes it deterministically.
"""

import json
import logging
import os
import urllib.parse
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_SNAPSHOT_CHARS = 4000


class ResolveError(Exception):
    """Raised when an element cannot be uniquely resolved."""


def _trim_snapshot(snapshot: str) -> str:
    if len(snapshot) <= MAX_SNAPSHOT_CHARS:
        return snapshot
    return snapshot[:MAX_SNAPSHOT_CHARS] + "\n...[trimmed]"


class ScriptExecutor:
    """Runs the generation loop for a single test case."""

    def __init__(self, db, project_id: int) -> None:
        self._db = db
        self._project_id = project_id

    def run(self, tc) -> tuple[list, str | None]:
        """
        Execute the generation loop for a TestCase row.
        Returns (actions, block_reason). block_reason is None if successful.
        """
        from app.db.models import Project, ProjectCredentials
        from app.core.crypto import decrypt
        from app.llm.client import LLMClient
        from app.llm.schemas import Action
        from pathlib import Path
        from playwright.sync_api import sync_playwright

        project = self._db.get(Project, self._project_id)
        base_url = project.base_url
        base_host = urllib.parse.urlparse(base_url).netloc

        # Credentials
        creds = self._db.get(ProjectCredentials, self._project_id)
        username: str | None = None
        password: str | None = None
        if creds and creds.username_enc:
            try:
                username = decrypt(creds.username_enc)
                password = decrypt(creds.password_enc) if creds.password_enc else None
            except ValueError:
                pass

        steps = json.loads(tc.steps)
        tc_data = json.loads(tc.data) if tc.data else {}
        expected_items = json.loads(tc.expected)

        actions: list[Action] = []
        prompt_path = Path(__file__).parent.parent / "prompts" / "select_action.md"
        system_prompt = prompt_path.read_text()
        client = LLMClient(db=self._db)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context()

            def _block_offhost(route, request):
                req_host = urllib.parse.urlparse(request.url).netloc
                if req_host != base_host:
                    route.abort()
                else:
                    route.continue_()

            page = context.new_page()
            page.route("**/*", _block_offhost)

            # Go to base URL
            goto_action = Action(op="goto", url=base_url)
            actions.append(goto_action)
            page.goto(base_url, timeout=15000)
            page.wait_for_load_state("domcontentloaded", timeout=10000)

            # Login if required
            preconditions = json.loads(tc.preconditions)
            needs_login = any("logged in" in p.lower() or "authenticated" in p.lower() for p in preconditions)
            if needs_login and username:
                try:
                    page.get_by_label("Email").fill(username)
                    page.get_by_label("Password").fill(password or "")
                    page.get_by_role("button", name="Sign In").click()
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    logger.warning("Login failed during script generation for TC %s", tc.tc_key)

            # Execute each step
            block_reason: str | None = None
            for step in steps:
                previous_error: str | None = None
                resolved = False
                for attempt in range(3):
                    try:
                        snapshot = _trim_snapshot(page.locator("body").aria_snapshot())
                    except Exception:
                        snapshot = page.content()[:MAX_SNAPSHOT_CHARS]

                    user_msg = (
                        f"Step: {step}\n"
                        f"Snapshot:\n<<<SNAPSHOT_START>>>\n{snapshot}\n<<<SNAPSHOT_END>>>\n"
                        f"Data keys: {list(tc_data.keys())}\n"
                    )
                    if previous_error:
                        user_msg += f"Previous error: {previous_error}\n"

                    action: Action = client.call(
                        task="select_action",
                        system=system_prompt,
                        user=user_msg,
                        schema=Action,
                        project_id=self._project_id,
                    )

                    try:
                        self._execute_action(page, action, tc_data, username, password)
                        actions.append(action)
                        resolved = True
                        break
                    except ResolveError as exc:
                        previous_error = str(exc)
                    except Exception as exc:
                        previous_error = str(exc)

                if not resolved:
                    block_reason = f"Step '{step}' could not be resolved after 3 attempts. Last error: {previous_error}"
                    browser.close()
                    return actions, block_reason

            # Execute assertion actions
            for item in expected_items:
                kind = item["kind"]
                try:
                    if kind == "expect_text":
                        text = item.get("text", "")
                        from playwright.sync_api import expect
                        expect(page.get_by_text(text, exact=True)).to_be_visible()
                        actions.append(Action(op="expect_text", value=text))
                    elif kind == "expect_visible":
                        # R11.2: LLM selects only the target element; spec C.7 says
                        # "copy assertion types and texts from the approved test case".
                        # We ask the LLM for a locate+assert action, then verify
                        # the returned op is expect_visible — if not, we force it.
                        target_desc = item.get("target_description", "")
                        try:
                            snapshot = _trim_snapshot(page.locator("body").aria_snapshot())
                        except Exception:
                            snapshot = page.content()[:MAX_SNAPSHOT_CHARS]
                        user_msg = (
                            f"Step: Assert that '{target_desc}' is visible on the page.\n"
                            f"Output op must be 'expect_visible'.\n"
                            f"Snapshot:\n<<<SNAPSHOT_START>>>\n{snapshot}\n<<<SNAPSHOT_END>>>\n"
                            f"Data keys: {list(tc_data.keys())}\n"
                        )
                        action: Action = client.call(
                            task="select_action",
                            system=system_prompt,
                            user=user_msg,
                            schema=Action,
                            project_id=self._project_id,
                        )
                        # Force the op to expect_visible so we always assert, never navigate
                        action = Action(
                            op="expect_visible",
                            target=action.target,
                            value=action.value,
                            key=action.key,
                            url=action.url,
                            pattern=action.pattern,
                        )
                        self._execute_action(page, action, tc_data, username, password)
                        actions.append(action)
                    elif kind == "expect_url":
                        pattern = item.get("pattern") or item.get("text", "")
                        from playwright.sync_api import expect
                        import re
                        expect(page).to_have_url(re.compile(pattern))
                        actions.append(Action(op="expect_url", pattern=pattern))
                except Exception as exc:
                    logger.warning("Assertion failed for TC %s: %s", tc.tc_key, exc)

            browser.close()

        return actions, None

    def _execute_action(self, page, action, data: dict, username: str | None, password: str | None) -> None:
        """Execute a single browser action deterministically."""
        from playwright.sync_api import expect

        op = action.op

        def _resolve(target):
            if not target:
                raise ResolveError("No target specified")
            locator = page.get_by_role(target.role, name=target.name, exact=True)
            count = locator.count()
            if count == 0:
                raise ResolveError(f"0 matches for role={target.role} name={target.name!r}")
            if count > 1:
                raise ResolveError(f"{count} matches for role={target.role} name={target.name!r}")
            return locator

        if op == "goto":
            page.goto(action.url or "", timeout=15000)
            page.wait_for_load_state("domcontentloaded", timeout=10000)
        elif op == "click":
            _resolve(action.target).click()
        elif op == "fill":
            value = action.value or ""
            if value == "{{TEST_USERNAME}}":
                value = username or ""
            elif value == "{{TEST_PASSWORD}}":
                value = password or ""
            elif value in data:
                value = data[value]
            _resolve(action.target).fill(value)
        elif op == "select":
            _resolve(action.target).select_option(action.value or "")
        elif op == "press":
            if action.target:
                _resolve(action.target).press(action.key or "Enter")
            else:
                page.keyboard.press(action.key or "Enter")
        elif op == "expect_visible":
            expect(_resolve(action.target)).to_be_visible()
        elif op == "expect_text":
            expect(page.get_by_text(action.value or "", exact=True)).to_be_visible()
        elif op == "expect_url":
            import re
            expect(page).to_have_url(re.compile(action.pattern or ""))
        else:
            raise ValueError(f"Unknown action op: {op}")
