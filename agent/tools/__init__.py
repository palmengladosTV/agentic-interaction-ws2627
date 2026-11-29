"""The tools the model can call: three read mock data via DATA_BASE_URL, one creates appointments.

Every tool module has NAME, definition(data) for the model, describe(arguments) for the user, and
run(arguments, data) that returns the result as a dict. Problems with the arguments or the data
come back as results, never raised.
"""

import json

from ..data_service import DataService
from . import calendar_day, connections, create_appointment, weather
from .args import ToolInputError

_TOOLS = {
    module.NAME: module for module in (calendar_day, weather, connections, create_appointment)
}

# The one place that says which tools are irreversible: they change something the agent cannot
# take back. Only these calls go through the approval step; all other tools run without asking.
IRREVERSIBLE = frozenset({create_appointment.NAME})


def definitions(data: DataService) -> list[dict]:
    """Name, purpose and parameters of every tool as the model gets them."""
    return [module.definition(data) for module in _TOOLS.values()]


def is_irreversible(name: str) -> bool:
    return name in IRREVERSIBLE


def describe(name: str, arguments: str) -> str:
    """One tool call in words, e.g. 'read the calendar of 2026-10-29'."""
    module = _TOOLS.get(name)
    try:
        parsed = json.loads(arguments or "{}")
        if module is not None and isinstance(parsed, dict):
            return module.describe(parsed)
    except json.JSONDecodeError:
        pass
    return f"{name}({arguments})"


def check(name: str, arguments: str) -> dict | None:
    """The error result a call would get without doing anything, or None if it can run.

    Lets the approval step skip calls that would fail anyway. Tools without a check() of their own
    are only checked for a known name and valid JSON.
    """
    try:
        module, parsed = _resolve(name, arguments)
        if hasattr(module, "check"):
            module.check(parsed)
    except ToolInputError as err:
        return {"error": str(err)}
    return None


def run(name: str, arguments: str, data: DataService) -> dict:
    """Execute one tool call whose arguments arrive as a JSON string from the model."""
    try:
        module, parsed = _resolve(name, arguments)
        return module.run(parsed, data)
    except ToolInputError as err:
        return {"error": str(err)}


def _resolve(name: str, arguments: str):
    """The tool module and the parsed arguments of a call. Raises ToolInputError if invalid."""
    module = _TOOLS.get(name)
    if module is None:
        raise ToolInputError(f"unknown tool {name!r}, available: {', '.join(_TOOLS)}")
    try:
        parsed = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        raise ToolInputError(f"arguments are not valid JSON: {arguments!r}") from None
    if not isinstance(parsed, dict):
        raise ToolInputError("arguments must be a JSON object")
    return module, parsed
