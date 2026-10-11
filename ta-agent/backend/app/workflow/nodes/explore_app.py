"""
Node: explore_app — read-only browser exploration per R9, C.8.
"""

import logging
import urllib.parse
from collections import deque
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)

_SKIP_PATTERNS = ["logout", "log-out", "sign-out", "signout", "delete", "remove"]


def _should_skip_link(href: str, text: str) -> bool:
    combined = (href + " " + text).lower()
    return any(p in combined for p in _SKIP_PATTERNS)


def _same_origin(base_url: str, url: str) -> bool:
    base = urllib.parse.urlparse(base_url)
    target = urllib.parse.urlparse(url)
    return base.scheme == target.scheme and base.netloc == target.netloc


def _trim_snapshot(snapshot: str, max_chars: int = 4000) -> str:
    if len(snapshot) <= max_chars:
        return snapshot
    return snapshot[:max_chars] + "\n...[trimmed]"


def explore_app(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import Project, ProjectCredentials, AppPage
    from app.core.crypto import decrypt
    from app.core.url_safety import validate_target_url
    from app.config import get_settings

    project_id = state["project_id"]
    db = SessionLocal()
    settings = get_settings()

    try:
        project = db.get(Project, project_id)
        if not project:
            return {**state, "stage": "explore_app", "error": "Project not found"}

        project.status = "EXPLORING"
        project.stage = "explore_app"
        db.commit()

        base_url = project.base_url

        # Validate URL again before browser session (DNS may have changed)
        try:
            validate_target_url(base_url)
        except ValueError as exc:
            error_msg = str(exc)
            project.status = "FAILED"
            db.commit()
            return {**state, "stage": "explore_app", "error": error_msg}

        # Get credentials
        creds = db.get(ProjectCredentials, project_id)
        username: str | None = None
        password: str | None = None
        if creds and creds.username_enc:
            try:
                username = decrypt(creds.username_enc)
                password = decrypt(creds.password_enc) if creds.password_enc else None
            except ValueError:
                logger.warning("Could not decrypt credentials for project %d", project_id)

        base_host = urllib.parse.urlparse(base_url).netloc

        # Run Playwright
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return {**state, "stage": "explore_app", "error": "Playwright is not installed."}

        pages_visited: list[dict] = []
        queue: deque[tuple[str, int]] = deque([(base_url, 0)])
        visited: set[str] = set()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context()

            # Block off-host requests per R5.3
            def _block_offhost(route, request):
                req_host = urllib.parse.urlparse(request.url).netloc
                if req_host != base_host:
                    route.abort()
                else:
                    route.continue_()

            page = context.new_page()
            page.route("**/*", _block_offhost)

            # Login if credentials are available
            if username:
                try:
                    # Navigate directly to /login (or base_url — the demo app redirects)
                    login_url = base_url.rstrip("/") + "/login"
                    page.goto(login_url, timeout=15000)
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                    # Best-effort login: fill username and password fields
                    page.get_by_label("Email").fill(username)
                    page.get_by_label("Password").fill(password or "")
                    page.get_by_role("button", name="Sign In").click()
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                    logger.info("Logged in to %s as %s", base_url, username)
                except Exception:
                    logger.warning("Login attempt failed for project %d", project_id)

            max_pages = settings.explore_max_pages
            max_depth = settings.explore_max_depth

            while queue and len(pages_visited) < max_pages:
                url, depth = queue.popleft()
                if url in visited:
                    continue
                if depth > max_depth:
                    continue
                visited.add(url)

                try:
                    page.goto(url, timeout=15000)
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                    title = page.title()

                    # Get accessibility snapshot
                    try:
                        snapshot_raw = page.locator("body").aria_snapshot()
                    except Exception:
                        snapshot_raw = page.content()

                    snapshot = _trim_snapshot(snapshot_raw)

                    pages_visited.append({
                        "url": url,
                        "title": title,
                        "depth": depth,
                        "snapshot": snapshot,
                    })

                    # Find same-origin links
                    if depth < max_depth:
                        anchors = page.locator("a[href]").all()
                        for anchor in anchors:
                            try:
                                href = anchor.get_attribute("href") or ""
                                text = anchor.inner_text()
                                full_url = urllib.parse.urljoin(url, href)
                                if (
                                    full_url not in visited
                                    and _same_origin(base_url, full_url)
                                    and not _should_skip_link(href, text)
                                ):
                                    queue.append((full_url, depth + 1))
                            except Exception:
                                pass

                    logger.info("Explored: %s (depth %d)", url, depth)
                except Exception as exc:
                    logger.warning("Could not explore %s: %s", url, exc)

            browser.close()

        if not pages_visited:
            project.status = "FAILED"
            db.commit()
            return {**state, "stage": "explore_app", "error": f"Base URL {base_url} was unreachable or no pages could be explored."}

        # Store pages
        # Clear old pages first
        db.query(AppPage).filter(AppPage.project_id == project_id).delete()
        for p in pages_visited:
            row = AppPage(
                project_id=project_id,
                url=p["url"],
                title=p["title"],
                depth=p["depth"],
                snapshot=p["snapshot"],
            )
            db.add(row)

        db.commit()
        logger.info("Explored %d pages for project %d", len(pages_visited), project_id)
        return {**state, "stage": "explore_app", "error": None}
    finally:
        db.close()
