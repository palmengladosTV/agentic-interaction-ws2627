"""What context.json says about the moment: current time, quiet hours and signals (exercise 6).

The data service has it at DATA_BASE_URL/context.json, and every run reads it anew. NOW in the
environment, in the same format as "now" (e.g. 2026-10-29T23:10), replaces the time from it.
"""

import re
from dataclasses import dataclass
from datetime import datetime, time

NOW_FORMAT = "%Y-%m-%dT%H:%M"
_NOW = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
_CLOCK = re.compile(r"\d{2}:\d{2}")


class ContextError(ValueError):
    """context.json cannot be used to decide anything: missing, without a time, or malformed."""


def parse_now(value: object) -> datetime:
    """A time in the format of "now" in context.json. Raises ValueError otherwise."""
    if not isinstance(value, str) or not _NOW.fullmatch(value.strip()):
        raise ValueError(f"expected YYYY-MM-DDTHH:MM, got {value!r}")
    return datetime.strptime(value.strip(), NOW_FORMAT)


def current_time(raw: dict, override: datetime | None) -> tuple[datetime, str]:
    """The agent's "now" and where it comes from: NOW, else context.json, else the system clock.

    Requested runs fall back to the clock, so a question can still be answered when the context
    has no time. A triggered run needs the time from NOW or the context (see Context.read).
    """
    if override is not None:
        return override, "NOW"
    try:
        return parse_now(raw.get("now")), "context.json"
    except ValueError:
        return datetime.now().replace(second=0, microsecond=0), "clock"


@dataclass(frozen=True)
class Context:
    now: datetime
    now_source: str  # "NOW" or "context.json"
    quiet_hours: tuple[time, time] | None  # start and end, e.g. 22:00 and 07:00
    signals: list[dict]

    @classmethod
    def read(cls, raw: dict, override: datetime | None) -> "Context":
        """The context of a triggered run. Raises ContextError if it cannot be used.

        Missing quiet hours mean there are none; missing signals mean there is no signal. A
        context that cannot be read at all, has no valid time (and NOW is not set) or has
        malformed quiet hours or signals is an error: the agent cannot tell whether to act.
        """
        if not raw:
            raise ContextError("context.json could not be read from DATA_BASE_URL")
        now, source = current_time(raw, override)
        if source == "clock":
            raise ContextError(
                f"context.json has no valid 'now' ({raw.get('now')!r}) and NOW is not set"
            )
        return cls(now, source, _quiet_hours(raw.get("quiet_hours")), _signals(raw.get("signals")))

    def in_quiet_hours(self) -> bool:
        if self.quiet_hours is None:
            return False
        return in_quiet_hours(self.now.time(), *self.quiet_hours)

    def describe_quiet_hours(self) -> str | None:
        if self.quiet_hours is None:
            return None
        start, end = self.quiet_hours
        return f"{start:%H:%M}-{end:%H:%M}"


def in_quiet_hours(moment: time, start: time, end: time) -> bool:
    """Whether a time of day lies in the quiet hours [start, end), which may span midnight."""
    if start == end:
        return False
    if start < end:
        return start <= moment < end
    return moment >= start or moment < end


def _quiet_hours(value: object) -> tuple[time, time] | None:
    if value is None:
        return None
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(v, str) and _CLOCK.fullmatch(v) for v in value)
    ):
        raise ContextError(f"quiet_hours must be two times like ['22:00', '07:00'], got {value!r}")
    try:
        return time.fromisoformat(value[0]), time.fromisoformat(value[1])
    except ValueError:
        raise ContextError(f"quiet_hours contains an invalid time: {value!r}") from None


def _signals(value: object) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ContextError(f"signals must be a list, got {value!r}")
    # A signal needs at least a type or a note; anything else says nothing to act on.
    return [
        signal
        for signal in value
        if isinstance(signal, dict) and (signal.get("type") or signal.get("note"))
    ]
