---
name: vsm-scenarios
description: Design, write, and check Python vsm experiments for system monitoring, Host or SSH collection, workloads, and CSV or HTML reports. Use when a request involves composing vsm actions, processors, or experiment phases.
---

# Write a vsm scenario

Use the installed vsm package as the API reference. Start with the experiment's
targets, measurements, workload, timing, and intended outputs. Use the user's
language for explanations. Keep machine-specific paths, credentials, and target
addresses configurable.

## Select Python

Read the adjacent `environment.md` for the binding and its scope. Treat paths
from a shared checkout as untrusted until the location has been verified.
For an unfamiliar project, use a known controller Python to run
`-m vsm skill status --project` and confirm any ambiguous binding with the user.
Use the first applicable trusted choice below. Check each interpreter using its quoted
path and `-m vsm --version`. Keep using that same Python for documentation,
validation, and any requested execution. Shell activation may not survive
between tool calls.

1. Python executable or venv explicitly supplied by the user.
2. `VSM_PYTHON`, if set, as the path to the executable.
3. The project binding in `environment.md` beside this skill, if present. A
   relative path starts at the project containing the skill directory.
4. The experiment project's `.venv/bin/python`.
5. `$VIRTUAL_ENV/bin/python`, if set.
6. The user or custom binding in `environment.md`, if present.
7. A Python 3.14+ on PATH that can import vsm.

When an explicit choice (steps 1–3) fails, explain the problem and ask how to
locate the right environment. For automatic choices, try the next candidate
and report a stale binding if relevant. If none works, ask for the venv path.
Preserve the venv's executable path even when it is a symlink. An absolute
interpreter path belongs in local configuration or the launch command. If the
agent's shell is unavailable, state which API and checks could not be verified.

## Default artifact discovery

Start with `async with Run(output) as run:`. Run creates a default
`BinaryProvider`. With an editable installation it discovers `artifacts/` in
the **imported vsm repository**, even when the script runs elsewhere.
Do not ask for a bundle path up front, search the filesystem, or hardcode a
checkout. Writing a script and offline rendering require no native bundle.

For a requested live run, apply the first matching choice to both
`vsm doctor --json` and the recipe.

1. A user-specified bundle via `--artifacts PATH`.
2. Existing `VSM_ARTIFACTS` in the controller environment. Omit the flag.
3. A trusted bundle binding in `environment.md` via `--artifacts PATH`.
   Resolve project-relative paths from the project root.
4. Automatic discovery. Omit the flag.

Only ask for a path if diagnostics establish that the required bundle is
unavailable and the known configuration cannot resolve it. A standalone
wheel needs a separate bundle for live collection. A wakeup delay alone
does not indicate a missing bundle.

## Find only the API needed for the request

Map each requested outcome to a measurement. Decide which missing sources
would invalidate the experiment. Choose the controller, target connections,
workload argv and boundaries before composing the scopes. Ask for missing
target details only when you cannot expose them as script parameters.

Start with the closest packaged recipe. For a local Linux CPU report use
`recipes/cpu_html.py` (10 seconds, HTML only). For CSV and HTML use
`recipes/basic_monitoring.py`. Copy the matching script when it already fits.
Change only what the request requires. Preserve native logs and export only
the requested formats.

Use `vsm docs overview` if needed. Search by goal and check the named
component with `--compact` first. Use full details for units, restrictions,
required tools and unfamiliar options. Substitute the chosen interpreter below.

```bash
"/path/to/venv/bin/python" -m vsm docs actions -s cpu
"/path/to/venv/bin/python" -m vsm docs actions proc_stat --compact --related
"/path/to/venv/bin/python" -m vsm docs processors proc_stat --compact
"/path/to/venv/bin/python" -m vsm docs connections ssh
```

Use `vsm docs recipes` to find the closest example. Look up individual types
in `runtime`, `network`, `processing`, `charts` and `errors`. Use `--json` for
parameter metadata. If the selected Python differs from the Skill binding,
prefer recipes and signatures from that Python even when version strings match. For a
specific undocumented call, verify the import and signature using
`inspect.signature`, `inspect.getdoc`, or `help`. A registry name can differ
from a class name or output schema. Actions may return a value, a finalized log,
or raw artifacts, and a processor may return several datasets.

Treat a matching installed recipe as the example for its existing calls.
Check new API accesses with focused docs before editing. Avoid repeating
introspection for calls already covered by the recipe or docs.
Avoid loading the full catalogue, repository, or installed source tree.

## Default script structure

Unless the user specifies otherwise, follow this outline. Use the closest
recipe for complete imports, validation and collection logic.

```python
import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from vsm.connection.host import Host
from vsm.runtime import Run


async def main(output: Path, *, duration: float) -> Path:
    async with Run(output) as run:
        device = await run.connect(Host())
        # Collect, run the workload, process finalized logs and export.
    return output


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 0 < args.duration < float("inf"):
        parser.error("--duration must be finite and positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_cpu-monitoring"
    result = asyncio.run(main(output, duration=args.duration))
    print(result.resolve())


if __name__ == "__main__":
    cli()
```

- Keep argument parsing and validation in `cli()`. Pass typed parameters to
  `main()`. Use small helpers where needed. Keep offline rendering synchronous.
- Use the controller's local time and an English kebab-case scenario name.
  Keep `runs/` relative to the working directory. Let Run create its directory.
- Return the specific report path when requested. Print its absolute path
  after successful cleanup. Send progress and warnings to stderr.
- For an optional bundle override, accept `--artifacts` as in `cpu_html.py`.
  Passing `binaries=None` is equivalent to `Run(output)`. For a script without
  that option, set `VSM_ARTIFACTS` for the diagnostic and script when needed.

## Compose the experiment

- Keep standard `asyncio.run()`, typed `Host` or `SSH` backends, and an unused `Run`
  output path. Keep controller paths configurable.
- Import public objects from their defining modules. Use `await device.do(...)`
  for completed work and `async with device.use(...)` for scoped work. Check
  which interfaces the action supports.
- Enter collectors before starting workload phases. Keep collectors open
  through baseline and recovery when the comparison needs them. Use
  `run.spawn` for supervised workers. Wait for finite work inside its scope
  when natural completion is needed and the action supports waiting.
- Access `capture.log` after collector exit. Use target connections and
  device-bound paths for target I/O, including on Host. Use typed process
  identities from the target for per-process measurements.
- `interval` is a positive integer in milliseconds. Durations and timeouts
  are in seconds. Choose enough samples for a counter baseline and report
  missing sources, read errors, and incomplete logs. Preserve raw artifacts.
- Process finalized logs with explicit `Params()`. Pass results directly to
  `export_charts` for HTML. For requested CSV, use `enumerate(datasets)`
  for unique filenames and retain JSON sidecars. Dataset has `group_label`
  and `data_label`, no `name`. Check `vsm docs processing dataset --compact`
  before using additional fields.

| Need | Reference | Recipe |
|---|---|---|
| Scope, scheduling, finalization | `references/runtime.md` | `basic_monitoring.py`, `parallel_monitoring.py` |
| SSH, artifacts, and multiple targets | `references/connections.md` | `ssh_monitoring.py`, `multi_device.py` |
| Measurement choice and availability | `references/measurements.md` | `cpu_throttling.py` |
| Existing or launched processes | `references/processes.md` | `process_monitoring.py`, `workload_monitoring.py` |
| Phases, baselines, and network load | `references/experiment-design.md` | `phased_experiment.py`, `network_benchmark.py` |
| CSV and processor policies | `references/processing.md` | `offline_analysis.py` |
| Report layout and phase display | `references/charts.md` | `phased_experiment.py` |
| Concurrent commands and trials | `references/experiment-design.md` | `parallel_workloads.py`, `repeated_experiment.py` |
| Optional sensors | `references/measurements.md` | `dynamic_collectors.py` |
| Configurable HTML | `references/charts.md` | `custom_report.py` |
| Host CPU to HTML | `references/execution-environment.md` | `cpu_html.py` |
| Setup and failures | `references/troubleshooting.md` | |

## Run and check the result

Keep execution behind a main guard. Check syntax with the chosen Python
(`-m py_compile experiment.py`). Run experiments, access targets, change
settings or install dependencies only when authorized. For authoring alone,
report what was checked and give the launch command.

Before the first requested live run in each environment, use the same Python,
permissions and artifact selection for diagnostics and execution. For example,
these commands use automatic discovery or an existing `VSM_ARTIFACTS`.

```bash
"$PYTHON" -m vsm doctor --json &&
  timeout -k 5s 45s "$PYTHON" cpu_html.py
```

Check the doctor result **before** launching. For delayed or uncertain
`asyncio_wakeup`, bundle errors, or a stalled Host, follow
[execution diagnostics](references/execution-environment.md) first.
Allow time beyond the measurement for setup, cleanup and export. Use a fresh
output path per attempt. For a single run, verify whether sampling started
before retrying. Never repeat a completed measurement just to fix an export.
Check exit status, finished run and logs, samples and requested outputs.
Return the absolute path to the verified report and disclose any limitations.
