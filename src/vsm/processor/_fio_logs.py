"""Decode fio per-thread windows without resampling independent clocks."""

from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import replace
from itertools import accumulate
from pathlib import Path

from vsm.chart.line import Line
from vsm.models import LogRef
from vsm.processing import Dataset, dataset
from vsm.processor._datasets import stable_empty
from vsm.util.fio import LOG_KINDS
from vsm.util.records import TextRecord

_OPERATIONS = ("read", "write", "trim")
_LATENCIES = ("p50_ms", "p95_ms", "p99_ms")


def _bin_ns(index: int) -> int:
    # fio plat_idx_to_val: 64 bins per power of two, represented by midpoints.
    if index < 128:
        return index
    width = 1 << (index // 64 - 1)
    return (64 + index % 64) * width + width // 2


def _percentiles(bins: list[int]) -> dict[str, float]:
    if len(bins) != 1856 or min(bins) < 0:
        raise ValueError("expected 1856 non-negative fio histogram counts")
    cumulative = list(accumulate(bins))
    count = cumulative[-1]
    if not count:
        return {}
    values = {}
    for key, percentile in zip(_LATENCIES, (50, 95, 99), strict=True):
        rank = (count * percentile + 99) // 100
        values[key] = _bin_ns(bisect_left(cumulative, rank)) / 1e6
    return values


def _window(kind: str, line: str) -> tuple[int, str, dict[str, float]]:
    fields = [int(field) for field in line.split(",")]
    if len(fields) < 4 or fields[0] < 0:
        raise ValueError("invalid fio window")
    if kind == "clat_hist":
        direction = fields[1]
        values = _percentiles(fields[3:])
    else:
        direction = fields[2]
        if fields[1] < 0:
            raise ValueError("negative fio rate")
        values = (
            {"bandwidth_bytes_per_second": fields[1] * 1024}
            if kind == "bw"
            else {"iops": fields[1]}
        )
    if direction not in range(3):
        raise ValueError("invalid fio direction")
    return fields[0], _OPERATIONS[direction], values


def _rows(path: Path, kind: str, origin_ns: int, interval: float) -> Iterator[dict[str, object]]:
    previous: dict[str, float] = {}
    with path.open() as stream:
        for number, line in enumerate(stream, 1):
            try:
                stamp, operation, values = _window(kind, line)
            except ValueError as exc:
                raise ValueError(f"{path.name}:{number}: {exc}") from exc
            elapsed = (stamp * 1_000_000 - origin_ns) / 1e9
            if elapsed < -0.001:
                raise ValueError(f"{path.name}: fio timestamp precedes the target clock origin")
            row = {"operation": operation, "metric": kind}
            last = previous.get(operation)
            if last is not None and elapsed - last > 1.5 * interval:
                yield {**row, "time": last + interval}
            yield {**row, "time": elapsed, **values}
            previous[operation] = elapsed


def timeline(source: LogRef[TextRecord], index: int, name: str, label: str) -> Dataset:
    interval = source.metadata.interval_seconds
    origin = source.metadata.time_origin
    if not interval or origin is None or origin.domain != "target_monotonic":
        raise ValueError("fio interval logs require target monotonic time and interval")
    rows = []
    warnings = []
    for kind in LOG_KINDS:
        path = source.path.with_name(f"fio_{kind}.{index}.log")
        if not source.complete and not path.exists():
            warnings.append(f"Missing partial fio log: {path.name}")
            continue
        start = len(rows)
        rows.extend(_rows(path, kind, origin.value_ns, interval))
        if len(rows) == start:
            warnings.append(f"No windows recorded in {path.name}")
    units = {
        "time": "s",
        "bandwidth_bytes_per_second": "B/s",
        "iops": "operations/s",
        **dict.fromkeys(_LATENCIES, "ms"),
    }
    charts = (
        Line(
            label="Fio throughput",
            y=("bandwidth_bytes_per_second",),
            ylabel="MiB/s",
            y_scale=1 / 2**20,
            where=(("metric", "bw"),),
            group_by=("operation",),
            markers=True,
        ),
        Line(
            label="Fio operations",
            y=("iops",),
            ylabel="operations/s",
            where=(("metric", "iops"),),
            group_by=("operation",),
            markers=True,
        ),
        Line(
            label="Fio completion latency",
            y=_LATENCIES,
            ylabel="ms",
            metric_labels=tuple((key, key.split("_")[0]) for key in _LATENCIES),
            where=(("metric", "clat_hist"),),
            group_by=("operation",),
            legend_only=("p50_ms", "p95_ms"),
            markers=True,
        ),
    )
    for row in rows:
        row.update(job=name, job_index=index)
        for key in units:
            row.setdefault(key, float("nan"))
    data = dataset(f"fio · {label}", rows, units=units, warnings=tuple(warnings), source=source)
    columns = ("job", "job_index", "operation", "metric", *units)
    return replace(stable_empty(data, columns, units), charts=charts)
