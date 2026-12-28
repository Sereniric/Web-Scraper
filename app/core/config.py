import math
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScraperConfig:
    database_path: Path = Path("data/scraper.db")
    log_path: Path = Path("data/scraper.log")
    max_pages: int = 100
    delay_seconds: float = 1.0
    request_timeout: int = 10
    user_agent: str = "Web-Scraper/1.0"
    same_domain: bool = True

    @classmethod
    def from_env(cls):
        config = cls(
            database_path=Path(
                os.getenv("SCRAPER_DB_PATH", "data/scraper.db")
            ).expanduser(),
            log_path=Path(
                os.getenv("SCRAPER_LOG_PATH", "data/scraper.log")
            ).expanduser(),
            max_pages=_read_int("SCRAPER_MAX_PAGES", 100),
            delay_seconds=_read_float("SCRAPER_DELAY_SECONDS", 1.0),
            request_timeout=_read_int("SCRAPER_REQUEST_TIMEOUT", 10),
            user_agent=os.getenv(
                "SCRAPER_USER_AGENT",
                "Web-Scraper/1.0",
            ),
            same_domain=_read_bool("SCRAPER_SAME_DOMAIN", True),
        )
        config.validate()
        return config

    def validate(self):
        if self.max_pages < 1:
            raise ValueError("SCRAPER_MAX_PAGES must be at least 1")
        if not math.isfinite(self.delay_seconds) or self.delay_seconds < 0:
            raise ValueError("SCRAPER_DELAY_SECONDS cannot be negative")
        if self.request_timeout < 1:
            raise ValueError("SCRAPER_REQUEST_TIMEOUT must be at least 1")
        if not self.user_agent.strip():
            raise ValueError("SCRAPER_USER_AGENT cannot be empty")


def _read_int(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _read_float(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc


def _read_bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false")