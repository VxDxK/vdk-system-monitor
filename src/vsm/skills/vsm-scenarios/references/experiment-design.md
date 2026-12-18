# Experiment design

Determine which metric supports the conclusion before choosing a collector.
Record baseline, workload and recovery for comparisons, and collect across
the entire timeline. Use `run.set_phase(name)` and `run.clear_phase()` to
record boundaries. Report the workload, polling interval, observation window,
device labels, and missing measurements.

For client/server scenarios, start the receiver and wait for action entry to
establish readiness, then run a bounded sender. Use an endpoint reachable
from the actual sending target and a free authorized port. Scope and stop the
sender before stopping the receiver. Compare repetitions with the same
workload settings and report variation.

## Keep workloads within the observation window

For commands that should overlap, put a task group *inside* the collector
scope. Both jobs must finish before the log is finalized. With an open device
and two finite argv tuples, the core of `parallel_workloads.py` is:

```python
async with device.use(ProcStat()) as cpu, asyncio.TaskGroup() as jobs:
    for argv in (first, second):
        jobs.create_task(device.do(Launch(argv=argv)))
source = cpu.log
```

Task scheduling alone does not establish simultaneous target-side starts.
Record actual timing if alignment matters. For a dependent client, enter the
server resource first. Start the client after server readiness.

## Phases and repetitions

Assign one coroutine to manage the run-wide phase stack. Call
`run.set_phase("Warmup")`, then `run.set_phase("Measured")` for the measured
window. Use `restore_phase()` to resume a parent phase or `clear_phase()` to
end the sequence. Include the workload exit and recovery in the experiment
design, and label warmup separately from measured work.

Use a new Run directory per trial. Hold argv, intervals and target selection
constant. A short command can finish before the second CPU sample. Verify
that each trial contains usable deltas and record failed trials explicitly.
Keep the trial number in the chart group label and the CSV path. See
`repeated_experiment.py` for labeling and combining results.
