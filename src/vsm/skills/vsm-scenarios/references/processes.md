# Process measurements

Discover existing processes with `await device.do(ScanProcesses(pattern=...))`.
For a launched workload, enter `device.use(Launch(argv=...))` and use
`await workload.processes()` while it lives. Select from the returned
`ProcessSet` with iteration and slicing. Pass it as `processes=selection` to
PidStat, ProcessIo and Smaps. Choose a long enough workload to allow attachment
and a baseline sample. Await finite workload completion before leaving the
launch scope when you need its result.

Process identities include device and startup information. Confirmed exits end
the corresponding series, so a report can contain an interval shorter than the
overall capture. Unexpected errors remain visible.

On Host a pattern passed as a command-line argument can match the controller
itself. Remove the controller identity with
`ProcessSet(item for item in matches if item.pid != os.getpid())` and check
the remaining selection. For SSH, controller and target PID spaces may be
unrelated. Inspect the chosen target names and identities before attributing
measurements to an application.
