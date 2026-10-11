"""
Application configuration — reads from environment variables only.
No hard-coded URLs, model IDs, or keys anywhere else.
"""

import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    # Security
    app_secret_key: str = "hAK-Rai9z8PiH0_HPEqoZA-3ATFxhp9fEc30J3tjyRU="
    session_secret: str = "ta_agent_session_secret_change_in_production"

    # NVIDIA / LLM
    nvidia_api_key: str = ""
    nvidia_embed_api_key: str = ""
    llm_base_url: str = "https://integrate.api.nvidia.com/v1"
    llm_model: str = "nvidia/nemotron-3-super-120b-a12b"
    llm_embed_model: str = "nvidia/nemotron-3-embed-1b"
    llm_temperature: float = 0.5
    llm_top_p: float = 1.0
    llm_max_tokens: int = 8192
    llm_rpm_limit: int = 30
    llm_max_retries: int = 2

    # App behaviour
    allow_private_targets: bool = False
    frontend_origin: str = "http://localhost:5173"
    max_upload_mb: int = 20
    explore_max_pages: int = 15
    explore_max_depth: int = 2

    # Paths
    db_path: str = "data/app.db"
    checkpoint_db_path: str = "data/checkpoints.db"
    chroma_path: str = "data/chroma"
    uploads_path: str = "data/uploads"
    projects_path: str = "data/projects"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
