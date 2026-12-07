"""python -m agent --trigger: one run without a task, as a cron entry would start it (exercise 6).

The agent reads context.json (time, quiet hours, signals) and this code, not the model, decides
whether to act: within the quiet hours or without a signal it does nothing and says why. Otherwise
the signals become the task of an ordinary agent run. Whether that run asks before an irreversible
action or acts directly is still decided by CONDITION.
"""

from dataclasses import dataclass

from . import core
from .config import Config
from .context import Context
from .data_service import DataService
from .run_log import RunLog

# How a signal of a known type becomes a task. {note} is the signal's own text.
SIGNAL_TASKS = {
    "travel_time": (
        "The calendar has no travel time between two appointments in different places: {note} "
        "Look up today's appointments and the train connections between the two places. If a "
        "train leaves after the first appointment ends, is still ahead of now and arrives before "
        "the second appointment starts, block the time from its departure to its arrival in the "
        "calendar as travel time. If no train fits, create nothing and report that there is no "
        "feasible connection, and why."
    ),
}
OTHER_SIGNAL_TASK = (
    "The context reports a signal of type {type}: {note} Find out with the tools whether "
    "something should be done. Create something only if there is a feasible solution; otherwise "
    "create nothing and report why."
)


@dataclass(frozen=True)
class Decision:
    act: bool
    reason: str  # one sentence for the user, printed on stdout
    skipped_because: list[str]  # "quiet_hours", "no_signal"; empty when the agent acts
    task: str | None  # the task for the agent run, only when it acts


def decide(context: Context) -> Decision:
    """The rule: act only outside the quiet hours and only on a signal. No model involved."""
    clock = f"{context.now:%Y-%m-%d %H:%M}"
    quiet_hours = context.describe_quiet_hours()
    reasons = []
    if context.in_quiet_hours():
        reasons.append(("quiet_hours", f"it is {clock}, within the quiet hours ({quiet_hours})"))
    if not context.signals:
        reasons.append(("no_signal", "the context has no signal"))
    if reasons:
        because = " and ".join(text for _, text in reasons)
        return Decision(False, f"Nothing to do: {because}.", [code for code, _ in reasons], None)

    kinds = ", ".join(str(signal.get("type") or "unnamed") for signal in context.signals)
    quiet = f", outside the quiet hours ({quiet_hours})" if quiet_hours else ""
    reason = f"Acting on signal {kinds}: it is {clock}{quiet}."
    return Decision(True, reason, [], task_for(context))


def task_for(context: Context) -> str:
    """The task the agent works on: what triggered it, when, and what to do about each signal."""
    parts = [
        f"This task comes from a signal in the context, not from a question of the user. It is now "
        f"{context.now:%A, %Y-%m-%d, %H:%M}."
    ]
    for number, signal in enumerate(context.signals, 1):
        kind = str(signal.get("type") or "unnamed")
        note = str(signal.get("note") or "").strip()
        template = SIGNAL_TASKS.get(kind, OTHER_SIGNAL_TASK)
        text = template.format(type=kind, note=note)
        parts.append(f"Signal {number}: {text}" if len(context.signals) > 1 else text)
    parts.append("Answer in English.")
    return "\n".join(parts)


def run(config: Config, log: RunLog, data: DataService) -> str:
    """One triggered run. Prints the reason at once (stdout) and returns the agent's answer, if any.

    Raises ContextError if the context cannot be used to decide.
    """
    context = Context.read(data.context, config.now)
    decision = decide(context)
    log.write(
        "trigger",
        ok=True,
        duration_ms=0,
        base_url=config.base_url,
        data_base_url=config.data_base_url,
        max_steps=config.max_steps,
        auto_approve=config.auto_approve,
        now=f"{context.now:%Y-%m-%dT%H:%M}",
        now_source=context.now_source,
        quiet_hours=context.describe_quiet_hours(),
        in_quiet_hours=context.in_quiet_hours(),
        signals=context.signals,
        decision="act" if decision.act else "skip",
        skipped_because=decision.skipped_because,
        reason=decision.reason,
        task=decision.task,
    )
    # The reason comes first, so in preview it is on screen before the plan and the question.
    print(decision.reason, flush=True)
    if not decision.act:
        # No model call, no tool: the run ends here, normally.
        log.write("final", ok=True, duration_ms=0, answer=decision.reason, acted=False)
        return ""
    return core.answer(decision.task, config, log, data, context.now)
