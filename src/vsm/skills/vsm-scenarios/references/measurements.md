# Measurement selection

Use `vsm docs actions -s TEXT` and inspect the named action for tools,
paths, permissions and result type. CPU load (`proc_stat`), frequency
(`cpu_freq`), and thermal throttle counters (`cpu_throttle`) describe
different things. Thermal zones and throttle counters depend on the target.
When a source is explicitly optional, report its absence and continue with
available metrics. Keep unexpected collector failures visible.

Specify positive integer milliseconds for polling intervals. Use seconds for
duration and timeout values. Sample past the initial baseline for rates and
allow enough time for each phase. Missing counter baselines and resets yield
unavailable rates. Check chart metadata for units such as Hz, bytes and ms.

## Configurable sensors

Open required resources first. Use `AsyncExitStack` when optional resources
depend on CLI selections. For each enabled sensor pair, keep the capture
with its processor. See `dynamic_collectors.py` for a complete example.

```python
async with AsyncExitStack() as stack:
    cpu = await stack.enter_async_context(device.use(ProcStat()))
    captures = [(cpu, CpuProcessor())]
    for action, processor in sensors:
        try:
            capture = await stack.enter_async_context(device.use(action))
        except CollectionSourcesUnavailable as error:
            print(f"{type(action).__name__} unavailable: {error}")
            continue
        captures.append((capture, processor))
    await asyncio.sleep(seconds)
```

Catch the documented missing-source exception only during entry of optional
collectors. Check each action. Some use the broader CapabilityUnavailable
exception, which can also indicate a broken artifact bundle. Unexpected
runtime errors propagate through the stack.
