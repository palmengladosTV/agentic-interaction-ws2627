"""Configuration from the environment, with .env as a fallback."""

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from .context import parse_now

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ("OPENAI_BASE_URL", "MODEL", "OPENAI_API_KEY", "DATA_BASE_URL")
# Upper bound on steps (model calls) per run, optionally overridden by MAX_STEPS. Without it, a
# model that keeps calling tools would loop forever, and every step resends the whole history.
DEFAULT_MAX_STEPS = 10
# The two study conditions (exercise 5). There is no default: a run without a valid CONDITION
# does not start, so no run ends up in a condition by accident.
CONDITIONS = ("preview", "direct")


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Config:
    base_url: str
    model: str
    api_key: str
    data_base_url: str
    condition: str
    max_steps: int = DEFAULT_MAX_STEPS
    auto_approve: bool = False
    # NOW replaces the time from context.json (exercise 6), e.g. 2026-10-29T23:10.
    now: datetime | None = None


def load_config() -> Config:
    # override=False: variables already set in the environment win over .env.
    load_dotenv(REPO_ROOT / ".env", override=False)
    missing = [name for name in REQUIRED if not os.environ.get(name)]
    if missing:
        raise ConfigError(
            f"missing configuration: {', '.join(missing)} (set them in the environment or in .env)"
        )
    return Config(
        base_url=os.environ["OPENAI_BASE_URL"],
        model=os.environ["MODEL"],
        api_key=os.environ["OPENAI_API_KEY"],
        data_base_url=os.environ["DATA_BASE_URL"].rstrip("/"),
        condition=_condition(),
        max_steps=_max_steps(),
        auto_approve=_auto_approve(),
        now=_now(),
    )


def _now() -> datetime | None:
    raw = os.environ.get("NOW", "").strip()
    if not raw:
        return None
    try:
        return parse_now(raw)
    except ValueError:
        raise ConfigError(
            f"NOW must have the format of 'now' in context.json, YYYY-MM-DDTHH:MM, got {raw!r}"
        ) from None


def _condition() -> str:
    raw = os.environ.get("CONDITION", "").strip()
    if raw.lower() not in CONDITIONS:
        found = f"got {raw!r}" if raw else "it is not set"
        raise ConfigError(
            f"CONDITION must be preview or direct, {found} "
            '(e.g. CONDITION=preview python -m agent "...")'
        )
    return raw.lower()


def _auto_approve() -> bool:
    """AUTO_APPROVE=1 approves every irreversible action in preview without asking."""
    raw = os.environ.get("AUTO_APPROVE", "").strip()
    if raw not in ("", "0", "1"):
        raise ConfigError(f"AUTO_APPROVE must be 1 or 0, got {raw!r}")
    return raw == "1"


def _max_steps() -> int:
    raw = os.environ.get("MAX_STEPS", "").strip()
    if not raw:
        return DEFAULT_MAX_STEPS
    if not raw.isdigit() or int(raw) < 1:
        raise ConfigError(f"MAX_STEPS must be a positive whole number, got {raw!r}")
    return int(raw)
