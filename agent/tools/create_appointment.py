"""create_appointment: adds an appointment to the local calendar file var/calendar.jsonl.

The only tool that changes something, and the agent has no tool to take it back: it is listed as
irreversible in tools/__init__.py. Each appointment is one JSON line with the fields of the mock
appointments. The mock data stay unchanged, and get_calendar_day keeps reading only from them.
"""

import json
import uuid

from ..config import REPO_ROOT
from ..data_service import DataService
from . import args

NAME = "create_appointment"
CALENDAR_FILE = REPO_ROOT / "var" / "calendar.jsonl"


def definition(data: DataService) -> dict:
    """Name, purpose and parameters as the model sees them (OpenAI tool format)."""
    return {
        "type": "function",
        "function": {
            "name": NAME,
            "description": (
                "Creates a new appointment in the user's calendar with date, start and end time, "
                "title and an optional location. Use it when the user asks to add, enter, schedule "
                "or block time in the calendar. It only adds an appointment; it cannot change, move "
                "or delete one. The result confirms what was created; get_calendar_day does not "
                "show appointments created here."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "The day, formatted as YYYY-MM-DD, e.g. 2026-10-29.",
                    },
                    "start": {"type": "string", "description": "Start time as HH:MM, e.g. 17:00."},
                    "end": {
                        "type": "string",
                        "description": "End time as HH:MM on the same day, after the start, e.g. 18:00.",
                    },
                    "title": {"type": "string", "description": "Short title, e.g. Buffer."},
                    "location": {
                        "type": "string",
                        "description": (
                            "Optional place, e.g. a room or online. Only set it if the user names "
                            "a place; otherwise leave it out."
                        ),
                    },
                },
                "required": ["date", "start", "end", "title"],
                "additionalProperties": False,
            },
        },
    }


def check(arguments: dict) -> dict:
    """The appointment the arguments describe, without an id. Raises ToolInputError if invalid.

    Runs before the approval step, so nobody is asked to approve a call that would fail anyway.
    """
    day = args.day(arguments)
    start, end = args.clock_time(arguments, "start"), args.clock_time(arguments, "end")
    if end <= start:
        raise args.ToolInputError(f"'end' ({end}) must be after 'start' ({start}) on the same day")
    return {
        "date": day,
        "start": start,
        "end": end,
        "all_day": False,
        "title": args.text(arguments, "title"),
        "location": args.optional_text(arguments, "location"),
    }


def describe(arguments: dict) -> str:
    """The call in words, for the plan, the question and the report."""
    where = f" at {arguments['location']}" if arguments.get("location") else ""
    return (
        f"create the appointment \"{arguments.get('title')}\" on {arguments.get('date')}, "
        f"{arguments.get('start')}-{arguments.get('end')}{where}"
    )


def run(arguments: dict, data: DataService) -> dict:
    # Same fields and order as the mock appointments; "local-" marks appointments created here.
    appointment = {"id": f"local-{uuid.uuid4().hex[:8]}", **check(arguments)}
    CALENDAR_FILE.parent.mkdir(parents=True, exist_ok=True)
    with CALENDAR_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(appointment, ensure_ascii=False) + "\n")
    return {"created": True, "appointment": appointment}
