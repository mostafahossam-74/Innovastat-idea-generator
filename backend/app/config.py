from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./innovastat.db"

    # AI agent
    ai_mode: Literal["claude", "mock"] = "mock"
    ai_model: str = "claude-opus-5-5"
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"

    # Literature sources
    literature_mode: Literal["live", "mock"] = "mock"
    ncbi_api_key: str | None = None
    ncbi_tool_name: str = "innovastat-idea-generator"
    ncbi_email: str | None = None
    pubmed_max_results: int = 40
    ctgov_max_results: int = 20
    prospero_enabled: bool = False
    prospero_search_url: str = "https://www.crd.york.ac.uk/prospero/api/search"
    http_timeout_seconds: float = 30.0

    # Monthly scheduler
    scheduler_enabled: bool = True
    scan_day_of_month: int = 1
    scan_hour_utc: int = 3

    cors_origins: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
