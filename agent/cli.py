"""One complete agent run: log file, answer on stdout, errors on stderr, exit code.

A run either answers a task from the command line or, with --trigger (exercise 6), decides by
itself from the context whether there is anything to do. Plan, approval question and report of the
condition (exercise 5) go to stderr.
"""

import sys
import time
from pathlib import Path

from . import core, trigger
from .config import REPO_ROOT, load_config
from .context import current_time
from .data_service import DataService
from .run_log import RunLog

LOG_DIR = REPO_ROOT / "logs"
USAGE = (
    'usage: CONDITION=preview|direct python -m agent "<question about the calendar>"\n'
    "       CONDITION=preview|direct python -m agent --trigger"
)
TRIGGER = "--trigger"


class UsageError(ValueError):
    pass


def run(question: str, triggered: bool = False) -> tuple[int, Path]:
    """Answer one question, or with triggered=True act on the context without a question.

    Returns the exit code and the path of the run's log file. The last line of every log says how
    the run ended: "final" (exit code 0) or "error" with fatal true and the exit code.
    """
    # Answers, plans and reports may contain characters the Windows console code page cannot
    # encode.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    question = question.strip()
    started = time.perf_counter()
    exit_code = 1

    with RunLog(LOG_DIR, origin="trigger" if triggered else "request") as log:
        try:
            if triggered and question:
                exit_code = 2
                raise UsageError(f"{TRIGGER} takes no task: the agent decides by itself\n{USAGE}")
            if not triggered and not question:
                exit_code = 2
                raise UsageError(USAGE)
            config = load_config()
            log.model = config.model
            log.condition = config.condition
            # index.json and context.json, read anew on every run.
            data = DataService.connect(config.data_base_url)
            if triggered:
                answer = trigger.run(config, log, data)
            else:
                now, now_source = current_time(data.context, config.now)
                log.write(
                    "user_task",
                    ok=True,
                    duration_ms=0,
                    task=question,
                    base_url=config.base_url,
                    data_base_url=config.data_base_url,
                    max_steps=config.max_steps,
                    auto_approve=config.auto_approve,
                    now=f"{now:%Y-%m-%dT%H:%M}",
                    now_source=now_source,
                )
                answer = core.answer(question, config, log, data, now)
            if answer:
                print(answer, flush=True)
            exit_code = 0
        except KeyboardInterrupt:
            exit_code = 130
            _log_end(log, started, "KeyboardInterrupt", "interrupted by the user", exit_code)
            raise
        except Exception as err:
            _log_end(log, started, type(err).__name__, str(err), exit_code)
            print(f"error: {err}", file=sys.stderr, flush=True)
    return exit_code, log.path


def _log_end(log: RunLog, started: float, error_type: str, error: str, exit_code: int) -> None:
    # The failing step is not always known, so duration_ms is the run time up to the error.
    log.write(
        "error",
        ok=False,
        duration_ms=round((time.perf_counter() - started) * 1000),
        fatal=True,
        error_type=error_type,
        error=error,
        exit_code=exit_code,
    )


def main() -> int:
    args = sys.argv[1:]
    triggered = TRIGGER in args
    question = " ".join(arg for arg in args if arg != TRIGGER)
    try:
        exit_code, _ = run(question, triggered=triggered)
    except KeyboardInterrupt:
        return 130
    return exit_code
