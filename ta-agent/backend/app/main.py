"""
FastAPI application — main entry point for the REST API.
Run: uvicorn app.main:app --reload
"""

import logging
import os
from contextlib import asynccontextmanager

# Load .env from repo root (parent of backend/) if present — safe no-op if missing
_env_path = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
if os.path.exists(_env_path):
    for _line in open(_env_path):
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k, _v)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.session import init_db

# Import routers
from app.api import auth, projects, documents, requirements, clarifications, testcases, runs

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown."""
    logger.info("Application starting. Initialising database.")
    init_db()
    os.makedirs("data", exist_ok=True)
    logger.info("Application ready.")
    yield
    logger.info("Application shutting down.")


app = FastAPI(
    title="Test Automation Agent API",
    description="REST API for the Test Automation Agent (POC)",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health check
@app.get("/health")
def health():
    return {"status": "ok"}


# Mount routers
app.include_router(auth.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(requirements.router, prefix="/api")
app.include_router(clarifications.router, prefix="/api")
app.include_router(testcases.router, prefix="/api")
app.include_router(runs.router, prefix="/api")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
