"""
Emitter — generates pytest files from test case + recorded actions using a Jinja2 template.
Per R11.4, C.7.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def emit_pytest_file(tc, actions: list, output_path: str, base_url: str) -> None:
    """
    Emit a pytest file from the test case and recorded actions.
    Credentials are always referenced as environment variables, never hard-coded.
    """
    from jinja2 import Environment, FileSystemLoader

    template_dir = Path(__file__).parent / "templates"
    env = Environment(loader=FileSystemLoader(str(template_dir)), autoescape=False)
    template = env.get_template("test_case.py.j2")

    actions_data = [a.model_dump() for a in actions]

    content = template.render(
        tc=tc,
        actions=actions_data,
        base_url=base_url,
    )

    Path(output_path).write_text(content, encoding="utf-8")
    logger.info("Emitted script: %s", output_path)
