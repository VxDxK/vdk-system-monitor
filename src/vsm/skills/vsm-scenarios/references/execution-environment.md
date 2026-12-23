# Execution diagnostics

Use the trusted controller interpreter in the same execution environment as
the script. Start with `"$PYTHON" -m vsm doctor --json`. Omit `--artifacts`
for automatic checkout discovery or an existing `VSM_ARTIFACTS`. Apply a
trusted Skill binding only if the user and environment supply no override.
Use the same selection for the recipe. This checks files and callbacks without
connecting to a target, starting a collector or consuming a measurement.

- Check `python.executable` and `vsm.location` against the intended environment.
- Inspect `artifacts.directory`, `tools` and any error. A wheel needs a trusted
  controller bundle, supplied explicitly or through `VSM_ARTIFACTS`. An editable
  installation discovers the imported repository's `artifacts/` regardless of
  the working directory. If the manifest is missing there, report its expected
  location and the checkout build command `just build-artifacts`. If the bundle
  is valid, proceed without asking for a path. Report hash or metadata failures
  separately and never silently switch bundles.
  The tool inventory checks for targetctl and rfpoll for Host CPU. Other actions
  may have different requirements. Target ABI, permissions, loader and sources
  are checked at execution time.
- Check `asyncio_wakeup.status`. With `ok`, proceed if other prerequisites hold.
  For `inconclusive` or `error`, inspect the message and repeat the bounded
  probe after addressing the issue. Repeated `delayed` samples near 300 ms
  suggest worker callbacks wait until a timer wakes the loop. Load can also
  delay callbacks. The probe cannot identify a specific sandbox rule.

## Host stalls before sampling

An empty Run directory, no collector log and a last message of “Connecting
to Host” suggest the startup phase. Clock calibration may be deploying
targetctl. A copied binary without execute permission can be an intermediate
state. Check wakeups before debugging chmod, rfpoll or the source tree.

Use the platform's normal approval flow for an authorized environment with
working wakeups. Repeat the doctor there, then run the unchanged script.
If unavailable, report the limitation. Only for a separate diagnostic, a
temporary launcher with a periodic timer (for example 100 ms) can test whether
callbacks resume. This changes scheduling and may affect the measurements.
Disclose it and keep it out of saved scenarios, normal recipes and vsm runtime.
Never bypass a denied permission.

## Bound the launch and verify the outcome

For a 10-second capture, an external `timeout -k 5s 45s` allows time for
imports, connection, finalization and rendering. Scale the limit for longer
workloads. The requested duration starts after collector entry. An external
kill may leave cleanup unconfirmed. Preserve diagnostic files.

For a single measurement, retry setup in a new directory only if collection
never started. If sampling started or status is uncertain, report the evidence
before another measurement. Reuse completed data for export repairs.
Check exit code zero, `run.json` status `finished`, and the finalized log
with actual samples covering the requested duration. For ProcStat look for
`/proc/stat` file records and a terminal `end`. Verify the requested HTML is
nonempty and contains the expected chart data. File inspection alone does
not verify browser interaction. Give the absolute report path.
