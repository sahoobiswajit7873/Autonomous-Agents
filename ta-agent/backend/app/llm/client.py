"""
LLMClient — single point of contact for all LLM calls.
Uses the OpenAI SDK pointed at NVIDIA's endpoint, matching the pattern:
    client = OpenAI(base_url=..., api_key=...)
    completion = client.chat.completions.create(model=..., messages=..., stream=False)

Implements: caching, rate limiting, retries, schema validation, logging per C.5 and R15.
"""

import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import TypeVar

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

PROMPT_VERSION_DEFAULT = "1.0"


def _strip_reasoning_and_fences(text: str) -> str:
    """Remove thinking/reasoning blocks and code fences from LLM output."""
    # Remove <thinking>...</thinking> or <reasoning>...</reasoning>
    text = re.sub(r"<(thinking|reasoning)>.*?</(thinking|reasoning)>", "", text, flags=re.DOTALL)
    # Remove ```json ... ``` or ``` ... ```
    text = re.sub(r"```(?:json)?\s*(.*?)\s*```", r"\1", text, flags=re.DOTALL)
    return text.strip()


def _repair_json(text: str) -> str:
    """
    Light-touch repair for common model JSON quirks before schema validation.

    Known issues with nvidia/nemotron-3-super-120b-a12b:
    1. Enum values written without quotes:
         "priority": P1        →  "priority": "P1"
         "type": positive      →  "type": "positive"
       Pattern: colon+space followed by a bare identifier (letters/digits/hyphens)
       that is NOT a JSON keyword (true/false/null) or number.
    2. Trailing commas before } or ] (strict JSON disallows them).
    """
    # Fix unquoted bare-word values.
    # Matches:  : WORD  followed by , } ] or newline
    # Skips:    true, false, null (JSON literals), numbers, already-quoted strings.
    _JSON_KEYWORDS = {'true', 'false', 'null'}

    def _quote_if_needed(m: re.Match) -> str:
        word = m.group(1)
        suffix = m.group(2)
        # Leave JSON literals and numbers alone
        if word in _JSON_KEYWORDS:
            return m.group(0)
        try:
            float(word)
            return m.group(0)
        except ValueError:
            pass
        return f': "{word}"{suffix}'

    text = re.sub(
        r':\s*([A-Za-z][A-Za-z0-9_\-]*)(\s*[,\}\]\n])',
        _quote_if_needed,
        text,
    )
    # Remove trailing commas before closing braces/brackets
    text = re.sub(r',\s*([}\]])', r'\1', text)
    return text


def _get_openai_client():
    """Return an OpenAI client pointed at the NVIDIA endpoint.
    SSL verification is disabled to work around macOS root CA issues.
    """
    import httpx
    from openai import OpenAI
    from app.config import get_settings
    settings = get_settings()
    return OpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.nvidia_api_key,
        http_client=httpx.Client(verify=False),
    )


class LLMClient:
    """
    Unified LLM call interface per Section C.5.
    Usage: client.call(task, system, user, schema, project_id)
    """

    def __init__(self, db=None) -> None:
        self._db = db

    def call(
        self,
        task: str,
        system: str,
        user: str,
        schema: type[T],
        project_id: int | None = None,
        prompt_version: str = PROMPT_VERSION_DEFAULT,
    ) -> T:
        from app.config import get_settings
        from app.core.ratelimit import get_limiter
        from app.llm.cache import get_cached, make_cache_key, set_cached

        settings = get_settings()
        model = settings.llm_model
        temperature = settings.llm_temperature
        top_p = settings.llm_top_p
        max_tokens = settings.llm_max_tokens
        max_retries = settings.llm_max_retries

        cache_key = make_cache_key(task, model, prompt_version, system, user, temperature, top_p)

        # 1. Check cache
        if self._db:
            cached = get_cached(self._db, cache_key)
            if cached:
                try:
                    result = schema.model_validate_json(cached)
                    self._log_call(project_id, task, model, None, None, cached=True, valid=True, latency_ms=0)
                    return result
                except ValidationError:
                    pass  # stale/invalid cached entry — fall through

        # 2. Acquire rate-limit token
        get_limiter().acquire()

        # 3. Call the model using the OpenAI SDK
        oai_client = _get_openai_client()

        last_user = user
        last_error: str | None = None
        result: T | None = None
        valid = False
        tokens_in: int | None = None
        tokens_out: int | None = None
        latency_ms: int | None = None

        for attempt in range(max_retries + 1):
            attempt_user = last_user
            if last_error and attempt > 0:
                attempt_user = (
                    last_user
                    + f"\n\nThe previous response failed schema validation: {last_error}\n"
                    + "Please output ONLY valid JSON matching the schema above, no prose."
                )

            t0 = time.monotonic()
            try:
                completion = oai_client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": attempt_user},
                    ],
                    temperature=temperature,
                    top_p=top_p,
                    max_tokens=max_tokens,
                    stream=False,
                )
                latency_ms = int((time.monotonic() - t0) * 1000)
                raw = completion.choices[0].message.content or ""

                if completion.usage:
                    tokens_in = completion.usage.prompt_tokens
                    tokens_out = completion.usage.completion_tokens

            except Exception as exc:
                err_str = str(exc)
                # Exponential backoff on rate-limit or server errors
                if "429" in err_str or "rate" in err_str.lower() or "5" in str(getattr(exc, "status_code", "")):
                    wait = 2 ** attempt
                    logger.warning("LLM error (attempt %d): %s. Retrying in %ds.", attempt + 1, exc, wait)
                    time.sleep(wait)
                    continue
                raise

            # 4. Strip reasoning/fences; repair common JSON quirks; parse; validate
            cleaned = _strip_reasoning_and_fences(raw)
            cleaned = _repair_json(cleaned)
            try:
                result = schema.model_validate_json(cleaned)
                valid = True
                last_error = None
                if self._db:
                    set_cached(self._db, cache_key, cleaned)
                break
            except (ValidationError, json.JSONDecodeError) as exc:
                last_error = str(exc)
                logger.warning(
                    "LLM validation failed (attempt %d/%d): %s",
                    attempt + 1, max_retries + 1, last_error[:300],
                )

        self._log_call(
            project_id, task, model, tokens_in, tokens_out,
            cached=False, valid=valid, latency_ms=latency_ms
        )

        if not valid or result is None:
            raise ValueError(
                f"LLM call '{task}' failed after {max_retries + 1} attempts. "
                f"Last error: {last_error}"
            )

        return result

    def _log_call(
        self,
        project_id: int | None,
        task: str,
        model: str,
        tokens_in: int | None,
        tokens_out: int | None,
        cached: bool,
        valid: bool,
        latency_ms: int | None,
    ) -> None:
        if not self._db:
            return
        from app.db.models import LLMCall
        row = LLMCall(
            project_id=project_id,
            task=task,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cached=int(cached),
            valid=int(valid),
            latency_ms=latency_ms,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        try:
            self._db.add(row)
            self._db.commit()
        except Exception:
            logger.exception("Failed to log LLM call")
