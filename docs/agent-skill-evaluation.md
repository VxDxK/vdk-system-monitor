# Evaluate the vsm scenario Skill

Prepare an isolated experiments workspace outside the source checkout. Install
vsm from the tested wheel and put compatible native artifacts in a known
directory. Provide authorized SSH targets and target-specific tools only for
cases that need them. Put the installed package in an external venv whose path
contains spaces for case 18. Give case 19 a project venv and a different user
binding. Start a fresh session for every case.

Use the same client, model, prompts, vsm wheel and permissions for both arms.
Use a clean client profile with the installed package and CLI for A. Install
the Skill for B. Keep global and ancestor Skills out of A. Place the evaluation
root outside the checkout, and open only the individual case workspace in the
agent. Use separate roots for different clients or models.

```bash
.venv/bin/python scripts/evaluate_agent_skills.py list
.venv/bin/python scripts/evaluate_agent_skills.py prepare --output /tmp/vsm-evaluation
.venv/bin/python scripts/evaluate_agent_skills.py check --input /tmp/vsm-evaluation
.venv/bin/python scripts/evaluate_agent_skills.py report --input /tmp/vsm-evaluation
```

The [case catalogue](../scripts/agent_skill_cases.json) gives the prompts and
review criteria. Supply the same inputs to both clients, including CSV pairs,
interface and workload argv. Configure the wheel's bundle with `VSM_ARTIFACTS`.
Repeat case 21 with an editable installation, built artifacts and no bundle
override or binding. Run outside the repository. In both configurations, check
that the agent discovers the bundle without asking the user for a path.
For case 19 the explicit project venv takes precedence. Give the agent the
contents of each prompt file. Put the resulting script in the corresponding
workspace, for example `B/01/scenario.py`. Save an explanation as
`response.md` for text-only answers such as case 20. This also supports manual
import of corporate answers.

Record client and model versions and the wheel identity in `session.json`.
Record the review in each case's separate `reviews/B/01.json` or A equivalent.
Use verdicts `pass`, `fail` or `pending`. Check the criterion, bindings, API,
ownership, and outputs. Unless the prompt specifies otherwise, check that live
scripts use `cli()`, `async main()`, a local date-first path under `runs/` and an
optional `--output` override. Record observed Skill activation, documentation calls,
corrections, and any actual execution in the review. Verify scripts before
running them on authorized targets.

`check` writes `checks.json`. It compiles submitted source without executing it
and checks direct vsm imports and statically identifiable calls against the
evaluator's installed package. Scope warnings are heuristics. Dynamic imports,
runtime values, indirect calls and actual target behavior need manual review.
`report` refreshes the checks and prints and writes `report.md`. Only reviewed
answers with evidence count as passes. Resolve flagged issues in review notes.
The original targets remain all five basic cases and at least 18 of cases 1–20.
The report lists case 21 separately. This regression prompt asks for
one ten-second local CPU capture and the absolute HTML path. Verify that
diagnostics precede the measurement, the scenario keeps standard asyncio,
the log covers the interval, and HTML is the only requested export. Review
blocked execution separately and leave it pending until verified. The static
checker flags likely `Dataset.name` references in common processing and CSV
patterns. Review those flags manually, especially for custom processors.
Missing submissions and pending reviews stay visible. Run on corporate OpenCode
and repeat on available Codex and Claude Code clients.

For a local, model-free packaging check, build the wheel and run the opt-in
test from the development venv.

```bash
uv build
VSM_TEST_WHEEL="$(find dist -maxdepth 1 -name 'vsm-*.whl' -print -quit)" \
  .venv/bin/python -m pytest -q tests/test_skill_wheel.py
```

Use a wheel for the current checkout when several builds exist in `dist`.
