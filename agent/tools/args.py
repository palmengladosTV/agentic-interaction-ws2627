"""Checking the arguments the model passes to a tool."""

import re
from datetime import date

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CLOCK_TIME = re.compile(r"(\d{1,2}):(\d{2})")


class ToolInputError(ValueError):
    """The model passed arguments the tool cannot use. The message goes back to the model."""


def text(args: dict, name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ToolInputError(f"parameter {name!r} (string) is required")
    return value.strip()


def day(args: dict, name: str = "date") -> str:
    value = text(args, name)
    try:
        if not _ISO_DATE.fullmatch(value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise ToolInputError(f"invalid date {value!r}, expected YYYY-MM-DD") from None
    return value


def clock_time(args: dict, name: str) -> str:
    """A time of day as HH:MM, the format of the mock appointments ("9:30" becomes "09:30")."""
    value = text(args, name)
    match = _CLOCK_TIME.fullmatch(value)
    if not match or int(match[1]) > 23 or int(match[2]) > 59:
        raise ToolInputError(f"invalid time {value!r} for {name!r}, expected HH:MM")
    return f"{int(match[1]):02d}:{match[2]}"


def optional_text(args: dict, name: str) -> str | None:
    """A text parameter the model may leave out, send empty or as null."""
    value = args.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise ToolInputError(f"parameter {name!r} must be a string")
    return value.strip()
