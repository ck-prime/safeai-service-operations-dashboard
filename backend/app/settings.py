from dataclasses import dataclass
from math import isfinite
from os import getenv
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    dataset: Path = ROOT / "data" / "service-usage.json"
    origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    error_warning: float = 1
    error_critical: float = 3
    latency_warning: float = 500
    latency_critical: float = 1000
    trend_warning: float = 25
    frontend_dist: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(ROOT / ".env")
        defaults = cls()
        environment = getenv("APP_ENV", "development")
        if environment not in {"development", "production"}:
            raise ValueError("APP_ENV must be development or production")
        frontend_dist = (
            (ROOT / getenv("FRONTEND_DIST", "frontend/dist")).resolve()
            if environment == "production"
            else None
        )
        origins = tuple(
            value.strip()
            for value in getenv("CORS_ORIGINS", ",".join(defaults.origins)).split(",")
            if value.strip()
        )
        for origin in origins:
            validate_origin(origin)
        thresholds = {
            key: float(getenv(key.upper(), str(getattr(defaults, key))))
            for key in (
                "error_warning",
                "error_critical",
                "latency_warning",
                "latency_critical",
                "trend_warning",
            )
        }
        if (
            any(not isfinite(value) or value <= 0 for value in thresholds.values())
            or not thresholds["error_warning"] < thresholds["error_critical"] <= 100
            or not thresholds["latency_warning"] < thresholds["latency_critical"]
        ):
            raise ValueError("Invalid dashboard thresholds")
        return cls(
            dataset=(ROOT / getenv("DATASET_PATH", str(defaults.dataset))).resolve(),
            origins=origins,
            frontend_dist=frontend_dist,
            **thresholds,
        )


def validate_origin(origin: str) -> None:
    try:
        url = urlsplit(origin)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username is not None
            or url.path
            or url.query
            or url.fragment
            or url.netloc.endswith(":")
            or url.port == 0
            or any(character.isspace() or character in "*?#\\" for character in origin)
        ):
            raise ValueError
    except ValueError as exc:
        raise ValueError("CORS_ORIGINS must contain explicit HTTP origins") from exc
