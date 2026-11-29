"""The two study conditions of exercise 5, set with CONDITION. Only this part differs between them.

preview: before each step runs, the agent shows its plan (the tool calls the model wants to make),
and before every irreversible action it asks, one action at a time. A no or no input means not
approved; AUTO_APPROVE=1 approves without asking.
direct: the agent runs every call at once and reports afterwards what it did.

The model gets the same system prompt, the same tools and the same model in both conditions and
is never told which one it runs in; a denial only reaches it as the result of the denied call.
Plan, question and report go to standard error, so standard output keeps only the answer.
"""

import sys
import time

from . import tools
from .config import Config
from .run_log import RunLog

YES = {"y", "yes", "j", "ja"}

# What the model gets as the tool result when the user does not approve an action.
NOT_APPROVED = {
    "approved": False,
    "message": (
        "The user did not approve this action, so it was not carried out and nothing was changed. "
        "Do not repeat it; say in your answer that it was not done."
    ),
}


def for_run(config: Config, log: RunLog) -> "Preview | Direct":
    if config.condition == "preview":
        return Preview(log, auto_approve=config.auto_approve)
    return Direct()


class Preview:
    """Show the plan before each step, ask before each irreversible action."""

    def __init__(self, log: RunLog, auto_approve: bool):
        self._log = log
        self._auto_approve = auto_approve

    def show_plan(self, step: int, calls: list[dict]) -> None:
        _say(f"Plan (step {step}):")
        for number, call in enumerate(calls, 1):
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            note = "  [irreversible, asks first]" if tools.is_irreversible(name) else ""
            _say(f"  {number}. {tools.describe(name, arguments)}{note}")

    def approve(self, step: int, call: dict, args: object) -> bool:
        """Ask before one irreversible call. Only a yes approves; no or no input denies."""
        name = call["function"]["name"]
        about = {"tool": name, "args": args, "step": step, "tool_call_id": call["id"]}
        question = (
            f"Carry out: {tools.describe(name, call['function']['arguments'])}? "
            "The agent cannot undo this. [y/N] "
        )
        self._log.write("approval_request", ok=True, question=question.strip(), **about)
        started = time.perf_counter()
        if self._auto_approve:
            _say(f"{question}y (AUTO_APPROVE=1)")
            answer = None
        else:
            print(question, end="", file=sys.stderr, flush=True)
            line = sys.stdin.readline()
            if not line.endswith("\n"):
                _say("")  # end of input: finish the question's line
            # An empty line and the end of input both count as no input.
            answer = line.strip() or None
        approved = self._auto_approve or (answer or "").lower() in YES
        self._log.write(
            "approval_granted" if approved else "approval_denied",
            ok=approved,
            duration_ms=round((time.perf_counter() - started) * 1000),
            answer=answer,
            auto_approve=self._auto_approve,
            **about,
        )
        _say("  -> approved" if approved else "  -> not approved, nothing was done")
        return approved

    def executed(self, call: dict, result: dict) -> None:
        pass

    def finish(self) -> None:
        pass


class Direct:
    """Run every call at once, report afterwards what was done."""

    def __init__(self):
        self._done: list[tuple[str, dict]] = []

    def show_plan(self, step: int, calls: list[dict]) -> None:
        pass

    def approve(self, step: int, call: dict, args: object) -> bool:
        return True

    def executed(self, call: dict, result: dict) -> None:
        name, arguments = call["function"]["name"], call["function"]["arguments"]
        self._done.append((tools.describe(name, arguments), result))

    def finish(self) -> None:
        if not self._done:
            return
        _say("Report:")
        for number, (what, result) in enumerate(self._done, 1):
            _say(f"  {number}. {what}: {_outcome(result)}")


def _outcome(result: dict) -> str:
    if "error" in result:
        return f"failed ({result['error']})"
    if result.get("data_available") is False:
        return "no data"
    return "done"


def _say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)
