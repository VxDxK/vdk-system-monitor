# Runtime and capture

Use `async with Run(output) as run:` in `async main()`. Let Run create the
fresh directory selected by `cli()`. Connect through `await run.connect`.
Use the returned device object to select a target. Labels are for display.
`device.do` awaits the result. `device.use` enters a resource and owns its cleanup.
Some launch-like actions support both with different return types.

Use nested resources or `AsyncExitStack` when measurements overlap. An action
might establish readiness by verifying input sources, starting a collector, or
observing a bound port. Check the named action's contract. A duration-free
collector normally stops on scope exit. `await capture.wait()` waits for an
attached finite process. The finalized capture log becomes available after exit.

Use `run.spawn(coroutine)` and await the returned handle when you need its
result. Normal exit drains supervised work. Failures cancel siblings and
trigger cleanup. Keep worker lifetimes inside the lifetimes of resources they use.
