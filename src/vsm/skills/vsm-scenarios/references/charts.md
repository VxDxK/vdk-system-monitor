# Reports

`export_charts(datasets, path)` writes self-contained Plotly HTML by default.
Use `ExportOptions` for backend and layout selection. The Matplotlib backend
supports static output. Chart definitions come from the measurement processor
or a purpose-built dataset definition.

Use `phase_dataset(run.phase_intervals)` after `run.clear_phase()` to put the
completed experiment timeline alongside measurement datasets. Use the same
time basis for comparisons across connections, and inspect timestamp quality
if cross-device alignment matters.

## Compose a report

The `custom_report.py` recipe combines completed phases with CPU and memory
datasets. For a two-column interactive report use:

```python
options = ExportOptions(backend=Backend.PLOTLY, layout=Layout.TABLE, columns=2)
export_charts(datasets, output / "report.html", options=options, title="CPU and memory")
```

For embedded static plots choose Backend.MATPLOTLIB. For separate chart files
choose Layout.FILES and supply a directory. To reuse a saved measurement
load its CSV pair through Dataset.from_csv. For bespoke charts, look up
`vsm docs charts line` or another chart class and select metric, series and
time columns using the actual dataframe and column units.
