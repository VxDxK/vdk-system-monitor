# Processing and CSV

Select a processor that accepts the log produced by the action. For a scoped
capture, get its log after exit. The async helper `await process(processor, log,
params=Params())` runs synchronous processing in a supervised thread.
Use strict defaults unless the experiment calls for supported partial data or
recorded read errors. Retain the processor's warnings.

For HTML alone pass the datasets directly to `export_charts`. Dataset labels
are `group_label` and `data_label`. There is no `Dataset.name`. For requested CSV,
use distinct, predictable filenames.

```python
for index, dataset in enumerate(datasets):
    dataset.to_csv(output / f"cpu-{index}.csv")
```

Keep `name.csv` alongside
`name.csv.json` so `Dataset.from_csv(path)` restores units, chart definitions,
and provenance. Give multiple results distinct filenames and keep the original
logs when repeat analysis is important.

## Concurrent processing and partial results

For independent finalized logs inside a Run, schedule work first and join each
handle before exporting the combined datasets.

```python
jobs = [run.spawn(process(p, c.log, params=Params())) for c, p in captures]
datasets = []
for job in jobs:
    datasets.extend(await job)
```

When the user requests partial results, inspect `log.complete` and the
processor's supported policies. `Params(allow_partial=True)` permits supported
incomplete logs. `allow_read_errors` is a separate choice. Include
`dataset.warnings` in the analysis and retain error diagnostics. Never fill
unavailable rates with zero.
