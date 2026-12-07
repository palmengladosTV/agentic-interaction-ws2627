"""Interactive console chat for trying out several questions in a row.

Start it with `python chat.py` (or by double-clicking it): it switches to the project's .venv on
its own. Every question is an independent agent run, exactly like `python -m agent "..."`, and
writes its own log file. The chat keeps no history between questions.

The condition of exercise 5 comes from the first argument (`python chat.py preview`), else from
CONDITION; if neither is set, the chat asks for it once at the start.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

# Re-start with the virtual environment's interpreter, so the packages from requirements.txt are
# available even when .venv was not activated.
if VENV_PYTHON.exists() and Path(sys.prefix).resolve() != VENV.resolve():
    try:
        sys.exit(subprocess.call([str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]]))
    except KeyboardInterrupt:
        sys.exit(0)

from agent.cli import run  # noqa: E402  (import only after the interpreter is settled)
from agent.config import CONDITIONS  # noqa: E402

EXIT_COMMANDS = {"exit", "quit", "q"}


def main() -> int:
    try:
        # Every run of this chat uses the same condition.
        os.environ["CONDITION"] = _choose_condition()
        print(f"Calendar agent - interactive test, CONDITION={os.environ['CONDITION']}")
        print("Every question is a separate run with its own log in logs/. Type 'exit' to quit,")
        print("or '--trigger' for a run without a question that acts on the context (exercise 6).")
        while True:
            question = input("\nYou: ").strip()
            if not question:
                continue
            if question.lower() in EXIT_COMMANDS:
                return 0

            # In preview, plan and questions come first (on stderr), then the answer.
            if question == "--trigger":
                exit_code, log_path = run("", triggered=True)
            else:
                exit_code, log_path = run(question)
            status = "" if exit_code == 0 else f"exit code {exit_code}, "
            print(f"({status}log: {log_path.relative_to(ROOT)})")
    except (EOFError, KeyboardInterrupt):
        # Ctrl+D / Ctrl+Z or Ctrl+C ends the chat.
        print()
        return 0


def _choose_condition() -> str:
    value = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CONDITION", "")
    value = value.strip().lower()
    while value not in CONDITIONS:
        if value:
            print(f"Unknown condition {value!r}.")
        value = input("Condition (preview/direct): ").strip().lower()
    return value


if __name__ == "__main__":
    sys.exit(main())
