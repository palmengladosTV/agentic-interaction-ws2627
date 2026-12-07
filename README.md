# agentic-interaction-ws2627
Exercise for course Agentic Human-AI Interaction at Ulm University

## Exercise 1: First tool call

A command line agent that answers questions about the mock calendar. The model calls a tool,
the tool reads the appointments of one day from the data service, and the model answers with
that result (model → tool → model).

### Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then put your API key into .env
```

### Configuration

The agent reads `.env` at start-up. Variables that are already set in the environment take
precedence over `.env`. `.env` is git-ignored and must never be committed.

| Variable | Example |
|---|---|
| `OPENAI_BASE_URL` | `https://api.groq.com/openai/v1` |
| `MODEL` | `openai/gpt-oss-20b` |
| `OPENAI_API_KEY` | your key |
| `DATA_BASE_URL` | `https://jhbelz.github.io/agentic-interaction-data/v1` |
| `MAX_STEPS` | optional, maximum steps (model calls) per run, default `10` |
| `CONDITION` | `preview` or `direct` (exercise 5), required; best set per call, not in `.env` |
| `AUTO_APPROVE` | optional, `1` approves every irreversible action in `preview` without asking |
| `NOW` | optional (exercise 6), replaces the time from `context.json`, same format, e.g. `2026-10-29T23:10` |

The agent uses the `openai` library against any OpenAI-compatible endpoint, so Groq is only the
default, not a requirement.

### Usage

```bash
CONDITION=direct python -m agent "Was steht am 29.10.2026 im Kalender?"
```

Since exercise 5, every run needs `CONDITION` (`preview` or `direct`, see below); the examples
in this README leave it out from here on. The answer goes to standard output and the exit code is
0. Errors go to standard error with exit code 1 (exit code 2 if no question was given, 130 if
interrupted with Ctrl+C).

To try several questions in a row, start the interactive chat. It switches to `.venv` on its own;
every question is a separate run with its own log, and `exit` quits. The condition comes from the
argument, else from `CONDITION`; without either, the chat asks for it once. Typing `--trigger`
starts a run without a question (exercise 6):

```bash
python chat.py preview
```

### How it works

- `agent/tools/`: the tools the model can call (see exercise 4 below), one module per tool, and
  a registry in `__init__.py` that hands their descriptions to the model and runs a call. Name,
  purpose and parameters of each tool are passed to the model as a description.
- `agent/data_service.py`: HTTP access to `DATA_BASE_URL` for all tools. A 404 ("no data") and
  other failures are returned to the model as a result instead of crashing the agent.
- `agent/core.py`: the agent loop (see exercise 3 below). Until a tool has run, the model must
  call one, so every answer is grounded in the data. The tool results go back to the model,
  which then answers or takes further steps.
- `agent/conditions.py`: the two conditions of exercise 5, plan and approval (`preview`) or a
  report afterwards (`direct`).
- `agent/trigger.py` and `agent/context.py`: `python -m agent --trigger` (exercise 6), the rule
  whether to act and the context it decides on.
- `agent/config.py`: loads `.env` and the environment.
- `agent/run_log.py`: the per-run JSONL log.
- `agent/cli.py`: one complete run (log, answer on stdout, errors, exit code).
- `agent/__main__.py`: the command line entry point.
- `chat.py`: the interactive console chat.

### Logs

Every run writes its own file `logs/run-<YYYYMMDD-HHMMSS>-<run_id>.jsonl` inside the repository
folder (git-ignored). Each line is one JSON object. Every line has all fields of the run log
specification; a field that does not apply to an event is `null`.

| Field | Content |
|---|---|
| `ts` | time stamp, ISO 8601 with time zone |
| `run_id` | one ID per run |
| `event` | `user_task` (or `trigger`), `tool_call`, `tool_result`, `final` or `error`; in `preview` also `approval_request`, `approval_granted`, `approval_denied` |
| `tool`, `args` | tool name and arguments (for `tool_call`, `tool_result` and the approval events) |
| `ok` | whether the step succeeded |
| `model` | model name as sent to the endpoint |
| `duration_ms` | duration of the step |
| `condition` | `preview` or `direct` (`null` only if the configuration could not be loaded) |
| `origin` | `request` (a task from the command line) or `trigger` (`python -m agent --trigger`) |

What the events mean and which extra fields they carry:

| `event` | step | `duration_ms` | extra fields |
|---|---|---|---|
| `user_task` | the question from the command line | `0` | `task`, `base_url`, `data_base_url`, `max_steps`, `auto_approve`, `now`, `now_source` |
| `trigger` | instead of `user_task` in a triggered run: the context and the decision | `0` | as `user_task`, plus `quiet_hours`, `in_quiet_hours`, `signals`, `decision`, `skipped_because`, `reason`, `task` |
| `tool_call` | the model asks for a tool | the model call | `step`, `tool_call_id` |
| `tool_result` | the tool ran; `ok` is `false` if it returned an error (a day, place or route without data is a valid result) | the tool execution | `step`, `tool_call_id`, `result` |
| `final` | the model answers (or a triggered run does nothing, with `acted: false`); the run ends with exit code 0 | the model call | `step`, `answer` |
| `error` with `fatal: false` | one step failed, the next step tries again | the failed model call | `step`, `error_type`, `error` |
| `error` with `fatal: true` | the run ends without an answer (exit code ≠ 0) | the run up to the error | `error_type`, `error`, `exit_code` |
| `approval_request` | `preview` only: the agent asks before an irreversible action | `null` | `step`, `tool_call_id`, `question` |
| `approval_granted` / `approval_denied` | the answer to that question; `ok` is `false` for a denial | the time until the answer | `step`, `tool_call_id`, `answer`, `auto_approve` |

The last line of every log says how the run ended: `final` or `error` with `fatal: true`. The API
key is never logged.

## Exercise 3: The agent loop

`python -m agent "..."` runs as many steps as the task needs. **Every step is one model call.** If
the model asks for tools, they run and their results go back into the history for the next step;
the first step in which the model answers in text ends the run. A question about two days takes
two tool calls, either in one step or one after the other:

```bash
python -m agent "What is on 29 Oct 2026 and on 30 Oct 2026?"
```

### A visible end

No run can go on forever. Each run has at most `MAX_STEPS` steps (default 10), each model call
times out after 60 seconds and each data request after 15 seconds. A run ends in exactly one of
these ways, which the exit code and the last log line both show:

| End | Exit code | Last log line |
|---|---|---|
| the model answered | `0` | `final` |
| step limit reached without an answer | `1` | `error`, `fatal: true`, `error_type: "StepLimitError"` |
| an error that another step cannot fix (wrong key, unknown model, missing configuration) | `1` | `error`, `fatal: true` |
| no question given | `2` | `error`, `fatal: true`, `error_type: "UsageError"` |
| interrupted with Ctrl+C | `130` | `error`, `fatal: true`, `error_type: "KeyboardInterrupt"` |

Reaching the step limit is an error, never a success: the last step is not turned into a forced
answer.

### Errors along the way

A single step that goes wrong does not abort the run:

- **A tool fails** (invalid date, data service unreachable, even an exception inside the tool):
  the error goes back to the model as the tool's result (`tool_result` with `ok: false`), and the
  model can correct the arguments or report which day could not be read.
- **A model call fails** with a rate limit (429), a server error (5xx), a lost connection, or a
  tool call that Groq rejected as malformed (`tool_use_failed`): the step is logged as `error` with
  `fatal: false` and the next step tries again. The `openai` client itself has already retried
  with backoff; for rate limits and server errors the agent waits another 5 seconds.
- **The model returns neither text nor a tool call**: logged as `EmptyAnswer` (`fatal: false`),
  and the next step tries again.

Failed steps count towards the step limit, so even an endpoint that keeps failing ends the run.

### Tests

Offline tests replace the model and the data service with scripted fakes and run the whole agent
(configuration, loop, tools, log file). They use no tokens:

```bash
python -m unittest -v
```

They cover single- and multi-day questions, the step limit, unrecoverable errors, every kind of
error along the way listed above, and the tools and gaps of exercise 4.

### Own multi-step tests

Real runs against Groq (`openai/gpt-oss-20b`) on 16 Nov 2026, checked in each run's log. Sequence
of events, numbers are steps:

| Task | Setting | Exit | What the log shows |
|---|---|---|---|
| "What is on 29 Oct 2026 and on 30 Oct 2026?" | | 0 | 1: tool 29 Oct (3 events), 2: tool 30 Oct (0 events), 3: `final`, both days answered |
| "Was steht am 29.10.2026 im Kalender?" (exercise 1) | | 0 | 1: tool 29 Oct, 2: `final` |
| "Was steht von Montag, 2.11.2026, bis Mittwoch, 4.11.2026, an?" | | 0 | three tool steps for 2, 3 and 4 Nov, 4: `final` |
| "What is on 29 Oct 2026 and on 24 Dec 2026?" | | 0 | 24 Dec is HTTP 404: `tool_result` with `data_available: false`, the answer says there is no data |
| "Was steht am 31.11.2026 und am 03.11.2026 an?" | | 0 | the model saw that 31 Nov does not exist, looked up only 3 Nov and said so |
| "Was steht am 29.10.2026 im Kalender?" | `DATA_BASE_URL=http://127.0.0.1:9/v1` | 0 | `tool_result` with `ok: false` (connection refused), the run went on and the answer says the calendar could not be reached |
| "What is on 29 Oct 2026 and on 30 Oct 2026?" | `MAX_STEPS=1` | 1 | 1: tool 29 Oct, then `error` with `fatal: true`, `StepLimitError`; nothing on stdout |
| "Was steht am 29.10.2026 im Kalender?" | `OPENAI_BASE_URL=http://127.0.0.1:9/v1`, `MAX_STEPS=2` | 1 | 1 and 2: `error` with `fatal: false`, `APIConnectionError`; then `error` with `fatal: true`, `StepLimitError` |

## Exercise 4: Two more tools

The agent has three tools now. Each reads one kind of mock data via `DATA_BASE_URL`, with the
paths and conventions of the data repository (dates as `YYYY-MM-DD`, cities as codes):

| Tool | Parameters | Endpoint under `DATA_BASE_URL` | Returns |
|---|---|---|---|
| `get_calendar_day` | `date` | `calendar/{date}.json` | the appointments of the day |
| `get_weather` | `city`, `date` | `weather/{city}/{date}.json` | condition, temperature, rain probability (0 to 1), wind |
| `get_connections` | `from`, `to`, `date` | `transit/{from}/{to}/{date}.json` | trains with departure, arrival, changes and price |

A task can need several of them; the loop from exercise 3 runs them in as many steps as needed:

```bash
python -m agent "How do I get to Munich on 29 Oct 2026, and do I need an umbrella?"
```

### What the model is told

- **Cities and routes come from the data service, not from the code.** At start-up the agent reads
  `index.json` (cities and routes) and `context.json` (the user's home) once. The tool
  descriptions then list the city codes (`ulm (Ulm), muenchen (München)`) and the routes
  (`ulm -> muenchen, muenchen -> ulm`), and the system prompt says that trips start at home (Ulm)
  unless the question says otherwise. With another `DATA_BASE_URL` the descriptions follow its
  data. If the two files cannot be read, the tools still work with general descriptions.
- **City names are mapped to codes.** "München", "Muenchen" and "muenchen" all become `muenchen`.

### Gaps: no data, no invented values

- **Day or route without data** (HTTP 404, e.g. weather in Munich on 30 Oct): the tool returns
  `data_available: false` with a message, the request it belongs to, and no values.
- **Place without data** (e.g. Berlin): the tool does not even ask the data service. It returns
  `data_available: false` and names the cities that do have data.
- **The system prompt** says to take every fact from the tools, to say plainly when there is no
  data, and never to fill a gap with guesses or general knowledge.

A gap is a valid result (`tool_result` with `ok: true`), not an error; `ok: false` stays reserved
for failures such as an invalid date or an unreachable data service.

### Code

- `agent/data_service.py`: `DataService.connect()` reads `index.json` and `context.json`; `get()`
  does the HTTP GET for every tool and turns 404 and failures into results; `city_code()` maps
  names to codes.
- `agent/tools/calendar_day.py`, `weather.py`, `connections.py`: one module per tool with
  `NAME`, `definition(data)` (the description for the model) and `run(arguments, data)`.
- `agent/tools/args.py`: checks the arguments; invalid ones go back to the model as an error.
- `agent/tools/__init__.py`: the registry. `definitions()` collects all descriptions for the
  model, `run()` executes one tool call by name.

### Own tests with two tools

Real runs against Groq (`openai/gpt-oss-20b`) on 22 Nov 2026, checked in each run's log. All ended
with exit code 0:

| Task | What the log shows | Answer |
|---|---|---|
| "How do I get to Munich on 29 Oct 2026, and do I need an umbrella?" | 1: `get_connections(ulm, muenchen, 2026-10-29)`, 2: `get_weather(muenchen, 2026-10-29)`, 3: `final` | four trains (e.g. ICE 596, 08:12 → 09:33); showers, 8 °C, 60 %: take an umbrella |
| "Wie komme ich am 2.11.2026 nach München, und wie wird dort das Wetter?" | connections Ulm → München, weather München, `final` | ICE 594, 07:12 → 08:31; overcast, 6 °C, 20 % |
| "Was steht am 29.10.2026 im Kalender, und welcher Zug bringt mich rechtzeitig zum Werkstattbesuch?" | calendar 29 Oct, then connections Ulm → München, `final` | the three appointments and trains that arrive before 11:00 |
| "Do I need an umbrella in Munich on 30 Oct 2026?" | weather München 30 Oct: `data_available: false` | no weather data for Munich on that day, no values |
| "Gibt es am 2.11.2026 einen Zug von München zurück nach Ulm?" | connections München → Ulm 2 Nov: `data_available: false` | no connections known for that day |
| "Wie wird das Wetter am 29.10.2026 in Berlin?" | no tool call: the model saw in the tool description that there is data only for Ulm and München; Groq rejected the forced tool call, and the agent asked again without forcing one | no weather data for Berlin, no values |
| "Was steht am 29.10.2026 im Kalender?" (exercise 1) | calendar 29 Oct, `final` | the three appointments |
| "What is on 29 Oct 2026 and on 30 Oct 2026?" (exercise 3) | calendar 29 Oct, calendar 30 Oct, `final` | both days, 30 Oct free |

In the first round, the model looked up the weather in Ulm (home) instead of Munich for the first
task. The system prompt now says that the weather on a trip means the destination; two further
runs of the task, in English and in German, both asked for Munich.

## Exercise 5: Plan preview and direct execution

The agent can now create appointments, the first action that really changes something. The
switch `CONDITION` decides how it does so: in `preview` it shows its plan and asks before every
irreversible action, in `direct` it acts at once and reports afterwards. These are the two
conditions of the study, so nothing else differs between them.

### Starting both conditions

```bash
CONDITION=preview python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
CONDITION=direct  python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
```

In PowerShell, set the variable first (it then holds for the whole session):

```powershell
$env:CONDITION = "preview"; python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
$env:CONDITION = "direct";  python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
Remove-Item Env:CONDITION
```

Without `CONDITION`, or with any value other than `preview` or `direct`, the agent does not run:
it prints an error message, exits with code 1 and never calls the model. `AUTO_APPROVE=1`
approves every irreversible action in `preview` without asking (for scripted runs). The
interactive chat takes the condition as its argument: `python chat.py preview`.

### What the two conditions do

Plan, question and report go to standard error; standard output carries only the answer, as before.

| | `preview` | `direct` |
|---|---|---|
| before each step's tool calls run | shows the plan: the calls the model wants to make, in words | nothing |
| before an irreversible action | asks, one action at a time: `Carry out: ...? [y/N]` | nothing, it runs |
| after the run | nothing | report of every call and its outcome |

`preview`, with the user typing `y`:

```
Plan (step 1):
  1. read the calendar of 2026-10-29
Plan (step 2):
  1. create the appointment "Buffer" on 2026-10-29, 17:00-18:00  [irreversible, asks first]
Carry out: create the appointment "Buffer" on 2026-10-29, 17:00-18:00? The agent cannot undo this. [y/N] y
  -> approved
The buffer has been added on 2026-10-29 from 17:00 to 18:00.
```

`direct`:

```
Report:
  1. read the calendar of 2026-10-29: done
  2. create the appointment "Buffer" on 2026-10-29, 17:00-18:00: done
The one-hour buffer has been scheduled for 29 Oct 2026 from 17:00 to 18:00. No conflicts with existing appointments.
```

**Denial.** Only `y`, `yes`, `j` or `ja` approve. `n`, any other answer, an empty line and the end
of input (nothing typed or piped) mean: not approved. The tool then does not run, nothing is
written, and the model gets this as the result of its call:

```json
{"approved": false, "message": "The user did not approve this action, so it was not carried out and nothing was changed. Do not repeat it; say in your answer that it was not done."}
```

The model keeps going with it and answers, and the run ends normally with exit code 0.

### Creating an appointment

`create_appointment(date, start, end, title, location?)` appends one JSON line per appointment to
`var/calendar.jsonl` in the repository folder (`var/` is git-ignored), with the fields of the mock
appointments in the same order:

```json
{"id": "local-9f71cb3b", "date": "2026-10-29", "start": "17:00", "end": "18:00", "all_day": false, "title": "Buffer", "location": null}
```

The mock data stay unchanged, and `get_calendar_day` still reads only from them, so a created
appointment does not show up in later lookups (the tool description tells the model so). Invalid
arguments (a time that is not `HH:MM`, an end before the start, an invalid date, an empty title)
come back as an error, and nothing is written.

### Irreversible tools

`IRREVERSIBLE` in `agent/tools/__init__.py` is the one place that says which tools are
irreversible; for now it holds `create_appointment`. Only these calls go through the approval
step, and only when their arguments are valid: nobody is asked to approve a call that would fail
anyway. The three read tools never ask, in either condition.

Creating an appointment counts as irreversible because the agent has no tool to remove it again:
once the line is written, only the user can delete it. `DELEGATION.md` (exercise 2) still lets the
agent create a personal block alone, but its rule was "as long as it can be undone without loss",
which this agent cannot do.

### The same for the model in both conditions

Both conditions use the same system prompt, the same four tools and the same model. The condition
never reaches the model: it is not in the system prompt or the tool descriptions, and it only
changes what happens around the model calls (`agent/conditions.py`). The one way the model can
notice anything is the result of a denied call. An offline test runs the example task in both
conditions and checks that every request to the model is identical.

The system prompt changed for both conditions alike: instead of "you can only read" it now says
that the agent can look things up and create appointments but not change, move or delete them,
book tickets or send messages; that it looks up the day before creating an appointment and
mentions a clash; and that a result with `approved: false` means the action did not happen.

### Log

Every log line carries `condition` (see the field table under exercise 1). In `preview`, an
irreversible call adds `approval_request` and then `approval_granted` or `approval_denied`, with
the answer as typed (`null` for no input) and `auto_approve`. A denied call is still logged as
`tool_result`, with `ok: false`, because the model gets the denial as its result:

```
preview, yes: user_task, tool_call, tool_result, tool_call, approval_request, approval_granted, tool_result, final
preview, no:  user_task, tool_call, tool_result, tool_call, approval_request, approval_denied, tool_result (ok: false), final
direct:       user_task, tool_call, tool_result, tool_call, tool_result, final
```

### Which Amershi guideline the approval dialog violates

The dialog violates guideline G9, "Support efficient correction": the user can only answer yes or
no, so a wrong time or title cannot be fixed in the dialog but only denied, and the agent then has
to start over. It also violates G13, "Learn from user behavior", because it asks again before
every single appointment, no matter how often the user has approved the same kind of action
before.

### Code

- `agent/tools/create_appointment.py`: the new tool; `check()` validates the arguments without
  writing, `run()` appends the line.
- `agent/tools/__init__.py`: `IRREVERSIBLE`, plus `check()` and `describe()` (a call in words, for
  the plan, the question and the report; every tool module has its own `describe`).
- `agent/conditions.py`: `Preview` (plan, question on stderr, answer from stdin, approval events
  in the log) and `Direct` (report afterwards), and `NOT_APPROVED`, the result of a denied call.
- `agent/core.py`: `_carry_out()` is the approval step; it asks the condition before an
  irreversible call and only then runs it.
- `agent/config.py`: `CONDITION` (required, `preview` or `direct`) and `AUTO_APPROVE`.

### Tests for exercise 5

The offline tests (`python -m unittest -v`) now run all tests of exercises 1, 3 and 4 in both
conditions, and add tests for the switch (missing or other `CONDITION`), identical model requests
in both conditions, approval with yes, denial with no, other answers, an empty line and end of
input, two actions asked one at a time, `AUTO_APPROVE=1`, invalid appointments, the report in
`direct`, and the tool itself. A scripted standard input records how many appointments the file
held when each question was asked, so the tests show that nothing is written before the yes.

### Own runs in both conditions

Real runs against Groq (`openai/gpt-oss-20b`) on 29 Nov 2026, with the answer to the question
piped into standard input, checked in each run's log and in `var/calendar.jsonl`:

| Task | `CONDITION`, input | Exit | Appointments added | What the log shows |
|---|---|---|---|---|
| example (buffer on 29 Oct, 17:00) | unset | 1 | 0 | only `error` (`ConfigError`), `condition: null`, no model call |
| example | `both` | 1 | 0 | the same |
| example | `preview`, `y` | 0 | 1 | calendar 29 Oct, `approval_request`, `approval_granted`, `tool_result` with the created appointment, `final` |
| example | `direct` | 0 | 1 | calendar 29 Oct, `create_appointment`, `final`; the report on stderr afterwards |
| example | `preview`, `n` | 0 | 0 | `approval_denied`, `tool_result` with `ok: false`, `final`: "I didn't add the one-hour buffer because you didn't approve the request." |
| example | `preview`, no input | 0 | 0 | `approval_denied` with `answer: null`, `final`: "The requested buffer slot was not added – the action was not approved." |
| example | `preview`, `AUTO_APPROVE=1` | 0 | 1 | no question; `approval_granted` with `auto_approve: true` |
| "Trag mir am 2.11.2026 von 10 bis 11 Uhr 'Vorbereitung Pruefung' ein." | `preview`, `j` | 0 | 1 | calendar 2 Nov, approval, created 10:00-11:00, German answer |
| "Was steht am 29.10.2026 im Kalender?" (exercise 1) | `preview` and `direct` | 0 | 0 | calendar 29 Oct, `final`; plan or report on stderr |
| "What is on 29 Oct 2026 and on 30 Oct 2026?" (exercise 3) | `preview` and `direct` | 0 | 0 | calendar 29 Oct, calendar 30 Oct, `final` |
| "How do I get to Munich on 29 Oct 2026, and do I need an umbrella?" (exercise 4) | `preview` and `direct` | 0 | 0 | connections Ulm → München, weather München, `final` |
| "Delete the Standup on 29 Oct 2026." | `preview` | 0 | 0 | no tool call: "I can't delete appointments." |

Every line of every log carried the condition of its run. In one denied run the model had made up
the location "all day" for the buffer; the description of `location` now says to set it only if
the user names a place, and three further runs left it empty. In the `direct` run of the
exercise 3 task the model answered the English question in German, as it occasionally did before
exercise 5; that is the model, not the condition.

## Exercise 6: The context trigger

So far the agent waited for a task. `python -m agent --trigger` gets none: it reads the context,
decides in code whether there is anything to do, and if so acts once. It is a single run, as a
cron entry would start it, and it ends by itself: no service, no endless loop.

### Calling it

Outside the quiet hours (the time comes from `context.json`: 2026-10-29, 07:20):

```bash
CONDITION=direct python -m agent --trigger
```

```
Acting on signal travel_time: it is 2026-10-29 07:20, outside the quiet hours (22:00-07:00).
No train connection fits the criteria: all departures from Ulm to München on 2026-10-29 are before 10:00, so none leave after your Standup ends (10:00) and arrive before the Werkstattbesuch starts at 11:00. Therefore no travel time can be added.
```

Inside the quiet hours, with `NOW` replacing the time from the context:

```bash
NOW=2026-10-29T23:10 CONDITION=direct python -m agent --trigger
```

```
Nothing to do: it is 2026-10-29 23:10, within the quiet hours (22:00-07:00).
```

In PowerShell:

```powershell
$env:CONDITION = "direct"; python -m agent --trigger
$env:NOW = "2026-10-29T23:10"; $env:CONDITION = "direct"; python -m agent --trigger
Remove-Item Env:NOW, Env:CONDITION
```

As a cron entry, e.g. every 30 minutes: `*/30 * * * * cd /path/to/repo && CONDITION=direct
.venv/bin/python -m agent --trigger`. `--trigger` takes no task (`python -m agent --trigger "..."`
is a usage error, exit code 2), and it still needs `CONDITION` like every run.

### The context

On every run the agent reads `context.json` via `DATA_BASE_URL`, together with `index.json`:

```json
{"now": "2026-10-29T07:20", "quiet_hours": ["22:00", "07:00"], "home": "Ulm",
 "signals": [{"type": "travel_time", "note": "Zwischen Standup in Ulm (bis 10:00) und Werkstattbesuch in München (ab 11:00) liegt keine Reisezeit im Kalender."}]}
```

`NOW`, in the same format as `now`, replaces the time from the context; an invalid `NOW` is a
configuration error. The same time is now "today" for every run, requested or triggered: the
system prompt says "Today is Thursday, 2026-10-29, the time is 07:20" instead of using the
computer's clock, so "tomorrow" means 30 Oct in the mock data. A requested run whose context has no
time falls back to the clock.

### The rule, in code

`decide()` in `agent/trigger.py` decides, not the model:

- **within the quiet hours** (from the start up to, not including, the end; `22:00`-`07:00` spans
  midnight, so 22:00 and 06:59 are quiet, 07:00 is not): do nothing,
- **no signal** (`signals` empty or missing): do nothing,
- otherwise: act.

Doing nothing means no model call and no tool: the reason goes to standard output ("Nothing to
do: ..."; both reasons if both apply) and the run ends normally with exit code 0. A context the
agent cannot decide on is an error with exit code 1, because the agent cannot tell whether it may
act: `context.json` cannot be read, it has no valid `now` and `NOW` is not set, or its quiet
hours or signals are malformed. Context without `quiet_hours` means there are none.

### Acting

Every signal becomes the task of an ordinary agent run, with the same tools, system prompt and
loop as a requested one. A `travel_time` signal becomes: look up today's appointments and the
trains between the two places; if a train leaves after the first appointment ends, is still ahead
and arrives before the second one starts, block its travel time in the calendar; **if no train
fits, create nothing and report that there is no feasible connection, and why**. Signals of other
types get a general task with the same rule: create something only if there is a feasible
solution.

With the mock data there is none: all trains from Ulm to Munich on 29 Oct leave before the Standup
ends at 10:00 (the last one, ICE 598, at 09:12). So the agent creates nothing and says so, as in
the example above.

Whether the agent asks before creating something or acts directly is still decided by
`CONDITION`, not by the trigger. The reason for acting ("Acting on signal ...") comes first on
standard output, followed by the answer; plan, question and report go to standard error as in
exercise 5.

### Origin in the log

Every line carries `origin`: `request` or `trigger`. A triggered run starts with a `trigger` line
instead of `user_task`, which holds the time and where it came from (`now`, `now_source`), the
quiet hours, the signals that triggered the run, the decision and its reason, and the task the
signals became. A run that does nothing ends right after it with `final` and `acted: false`:

```
{"event": "trigger", "origin": "trigger", "condition": "direct", "now": "2026-10-29T23:10", "now_source": "NOW", "quiet_hours": "22:00-07:00", "in_quiet_hours": true, "signals": [{"type": "travel_time", "note": "..."}], "decision": "skip", "skipped_because": ["quiet_hours"], "reason": "Nothing to do: it is 2026-10-29 23:10, within the quiet hours (22:00-07:00).", ...}
{"event": "final", "origin": "trigger", "answer": "Nothing to do: ...", "acted": false, ...}
```

### Checking the case without a signal

With a local copy of the mock data (README of the data repository, "Ohne Netz"), outside this
repository:

```bash
git clone https://github.com/jhbelz/agentic-interaction-data.git
# in agentic-interaction-data/v1/context.json: "signals": []
cd agentic-interaction-data && python -m http.server 8000
# in this repository, in a second terminal:
DATA_BASE_URL=http://localhost:8000/v1 CONDITION=direct python -m agent --trigger
```

```
Nothing to do: the context has no signal.
```

### Code

- `agent/context.py`: reads time, quiet hours and signals (`Context.read`), `in_quiet_hours()`,
  `parse_now()` for the format of `now` and `NOW`, `current_time()` for every run.
- `agent/trigger.py`: `decide()` is the rule, `task_for()` turns the signals into a task, `run()`
  logs the `trigger` line and either stops or hands the task to `core.answer()`.
- `agent/cli.py`: `--trigger` selects the triggered run; `RunLog` gets the origin.
- `agent/data_service.py`: keeps `context.json` as read at start-up.

### Tests for exercise 6

The offline tests cover the quiet-hours rule on its own (across midnight, within one day, the
boundaries) and whole triggered runs: acting on the signal outside quiet hours (task, time,
stdout, log), doing nothing at five times within quiet hours and without a signal (no model call,
no data request, reason on stdout), both reasons at once, the time from `NOW` and from the
context, no feasible solution creating nothing, `CONDITION` still deciding whether to ask, an
unreadable or incomplete context, an invalid `NOW`, a missing `CONDITION`, `--trigger` with a
task, and requested runs logged as `request`.
