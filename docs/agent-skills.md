# Use vsm with a coding agent

The `vsm-scenarios` Skill teaches an agent to compose experiments, select a
Python environment and look up the installed API. It includes brief references
and runnable examples. The wheel contains the Skill and the CLI docs.

## Install from a venv

On the Linux controller, invoke vsm with the Python that should supply its API.

```bash
~/PyVenv/bin/python -m vsm skill install opencode
~/PyVenv/bin/python -m vsm skill doctor opencode
```

Open your experiments directory in the agent and ask it to use
`vsm-scenarios`. For example, ask it to collect Host CPU and memory at 250 ms
for ten seconds and export CSV and HTML. With an editable install, `Run(output)`
discovers the imported repository's `artifacts/` from any working directory.
No bundle is needed for writing scripts or rendering existing data.

| Agent | User skill root | Project skill root |
|---|---|---|
| OpenCode | `~/.config/opencode/skills` or `$XDG_CONFIG_HOME/opencode/skills` | `.opencode/skills` |
| Codex | `~/.agents/skills` | `.agents/skills` |
| Claude Code | `~/.claude/skills` | `.claude/skills` |

Choose one or more agent names per invocation. OpenCode can also discover
Skills in Codex and Claude Code directories. A single visible copy is usually
enough when using multiple agents. The CLI reports potential duplicates.
Actual discovery depends on the client version, launch directory, and any
managed permissions. Consult the Agent Skills guides for
[OpenCode](https://opencode.ai/docs/skills/),
[Codex](https://learn.chatgpt.com/docs/build-skills), and
[Claude Code](https://code.claude.com/docs/en/skills).

```bash
.venv/bin/python -m vsm skill install codex --project
~/PyVenv/bin/python -m vsm skill install claude --project-dir /work/experiments
~/PyVenv/bin/python -m vsm skill install --dest /path/to/agent/skills
```

Use `vsm skill list` to see the supported destinations. For a manual install,
copy the packaged `vsm/skills/vsm-scenarios` directory to a client skill root and
tell the agent which Python to use. The installer stores the current executable
in `environment.md` and uses a project-relative path where possible. Treat a
binding to an external absolute path as local configuration. In a session you
can supply a different interpreter in the request or through `VSM_PYTHON`.

## Run a scenario with the defaults

Copy `recipes/cpu_html.py` from the installed Skill. It samples Host CPU for
ten seconds at 250 ms intervals. With an editable install and built artifacts,
or a configured `VSM_ARTIFACTS`, run the check and script from your experiment
directory.

```bash
~/PyVenv/bin/python -m vsm doctor --json &&
  timeout -k 5s 45s ~/PyVenv/bin/python cpu_html.py
```

Live recipes separate argument handling in `cli()` from the experiment in
`async main()`. Each prints the absolute report path after cleanup. By
default the output path starts with `runs/` in the current directory and
uses the controller's local timestamp through microseconds followed by the
scenario name, for example `runs/2026-12-22_09-15-30_123456_cpu-html/cpu.html`.
Use `--output PATH` for a specific unused run directory. Place options before
`--command` in workload recipes. Offline rendering uses synchronous `main()`
and an explicit `--report` path.

## Override native bundle discovery

`skill install` and `skill update` accept `--artifacts PATH` for the controller
directory containing `manifest.json`. Both the Python and bundle bindings are
stored in `environment.md` and `.vsm-install.json`. Paths inside a project
installation's project root are saved relative to it. An update keeps the
saved directory unless you supply a replacement. The installer does not save
ambient environment variables.

```bash
~/PyVenv/bin/python -m vsm skill update codex --artifacts /opt/vsm/artifacts
~/PyVenv/bin/python -m vsm skill doctor codex
~/PyVenv/bin/python -m vsm doctor --artifacts /opt/vsm/artifacts --json
```

The agent prefers an explicit path, then `VSM_ARTIFACTS`, then the trusted
Skill binding, then checkout discovery. It passes a saved path as
`--artifacts` to the diagnostic and script only when no override applies.
The runtime never reads agent configuration. In a standalone wheel, pass the
path yourself or set `VSM_ARTIFACTS` when running a script manually.

`skill doctor` reports the effective path and whether the manifest exists.
A missing explicitly configured manifest fails the check. An unbound Skill
can still be used for authoring. Before live execution, use
[controller diagnostics](cli.md#controller-diagnostics) to check bundle
integrity and asyncio wakeups. A delayed wakeup can stall Host startup before
the collector runs. Use an authorized environment with working wakeups and
keep the scenario's standard asyncio loop.

## Manage the installed copy

```bash
~/PyVenv/bin/python -m vsm skill status opencode
~/PyVenv/bin/python -m vsm skill update opencode --venv /opt/new-vsm --dry-run
~/PyVenv/bin/python -m vsm skill update opencode --python /opt/new-vsm/bin/python
~/PyVenv/bin/python -m vsm skill uninstall codex --project
```

Specify the same destination when updating or uninstalling. `status` checks
saved files. `doctor` uses the executing Python to check CLI access and the
bundle when it matches the binding. A different binding is reported with
a nonzero exit status. Inspect the path before selecting another interpreter
explicitly via `doctor --python PATH` or `doctor --venv DIR`. The interpreter
path in an installation manifest is never executed automatically. Without a scope flag, both check the user root and the
current directory's project root. With no agent names they check all supported
agents.

An update uses the existing binding. Run the command from that Python or
select an explicit replacement with `--python` or `--venv`. A different
invoking Python triggers an error even with `--force`. Keep the executable
path inside a venv, including symlinks. When multiple environments exist,
the Skill prioritizes the user's request, `VSM_PYTHON`, a trusted project
binding, the project's .venv, the active environment and finally the user
binding before trying PATH.

The installer preserves untracked files. Modified or missing managed files
require `--force` for repair, replacement, or removal. Directories with an
unmanaged copy of the Skill require manual handling. Use `--dry-run` to check
a destination before writing.

The [acceptance exercises](agent-skill-evaluation.md) cover discovery, scenario
quality, and environment selection in a standalone workspace.
