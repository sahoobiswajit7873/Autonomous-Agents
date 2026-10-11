"""
LLM response cache — stores and retrieves responses keyed by content hash.
"""

import hashlib
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def make_cache_key(task: str, model: str, prompt_version: str, system: str, user: str,
                   temperature: float, top_p: float) -> str:
    """Compute a stable SHA-256 cache key for an LLM call."""
    payload = json.dumps(
        {
            "task": task,
            "model": model,
            "prompt_version": prompt_version,
            "system": system,
            "user": user,
            "temperature": temperature,
            "top_p": top_p,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def get_cached(db, key: str) -> str | None:
    """Return cached response text if present, else None."""
    from app.db.models import LLMCache
    row = db.get(LLMCache, key)
    if row:
        logger.debug("LLM cache hit for key %s", key[:12])
        return row.response
    return None


def set_cached(db, key: str, response: str) -> None:
    """Store a response in the cache."""
    from app.db.models import LLMCache
    from datetime import datetime, timezone
    existing = db.get(LLMCache, key)
    if existing:
        return
    row = LLMCache(key=key, response=response,
                   created_at=datetime.now(timezone.utc).isoformat())
    db.add(row)
    db.commit()
    logger.debug("LLM cache set for key %s", key[:12])
