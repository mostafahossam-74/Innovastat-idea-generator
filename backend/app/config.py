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
    app_base_url: str = "http://localhost:5173"  # used to build links in e-mails

    # Background jobs. The worker runs inside the API process unless WORKER_ENABLED=false
    # (then run `python -m app.worker` separately). JOBS_INLINE runs jobs immediately (tests).
    worker_enabled: bool = True
    worker_poll_seconds: float = 2.0
    jobs_inline: bool = False

    # Authentication
    session_days: int = 14
    invite_days: int = 7
    allow_doctor_signup: bool = True
    seed_demo_password: str = "innovastat-demo"

    # E-mail (SMTP). Without SMTP_HOST, e-mails are written to the log instead of sent.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    mail_from: str = "Innovastat <no-reply@innovastat.example>"


@lru_cache
def get_settings() -> Settings:
    return Settings()
