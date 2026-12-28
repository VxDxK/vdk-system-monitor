"""Decode per-thread windows and combine fio reporting groups."""

from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import replace
from heapq import merge
from itertools import accumulate, groupby
from pathlib import Path

from vsm.chart.line import Line
from vsm.models import LogRef
from vsm.processing import Dataset, dataset
from vsm.processor._datasets import stable_empty
from vsm.util.fio import LOG_KINDS, FioGroup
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
    cumulative = list(accumulate(bins))
    count = cumulative[-1]
    if not count:
        return {}
    values = {}
    for key, percentile in zip(_LATENCIES, (50, 95, 99), strict=True):
        rank = (count * percentile + 99) // 100
        values[key] = _bin_ns(bisect_left(cumulative, rank)) / 1e6
    return values


type Sample = tuple[int, str, int, list[int]]


def _samples(path: Path, kind: str, member: int, origin_ns: int) -> Iterator[Sample]:
    previous = -1
    with path.open() as stream:
        for number, line in enumerate(stream, 1):
            try:
                fields = [int(field) for field in line.split(",")]
                if len(fields) < 4 or fields[0] < previous:
                    raise ValueError("invalid fio window or reversed timestamp")
                previous = fields[0]
                elapsed = fields[0] * 1_000_000 - origin_ns
                if elapsed < -1_000_000:
                    raise ValueError("fio timestamp precedes the target clock origin")
                if kind == "clat_hist":
                    direction = fields[1]
                    values = fields[3:]
                    if len(values) != 1856 or min(values) < 0:
                        raise ValueError("expected 1856 non-negative fio histogram counts")
                else:
                    direction = fields[2]
                    values = [fields[1]]
                    if fields[1] < 0:
                        raise ValueError("negative fio rate")
                if direction not in range(3):
                    raise ValueError("invalid fio direction")
            except ValueError as exc:
                raise ValueError(f"{path.name}:{number}: {exc}") from exc
            yield elapsed, _OPERATIONS[direction], member, values


def _aggregate(
    samples: Iterator[Sample], kind: str, step: int, warnings: list[str]
) -> Iterator[Sample]:
    """Merge a window at a time. Rates are snapshots, histograms are counts."""
    shifted = False
    for slot, batch in groupby(samples, key=lambda sample: (sample[0] + step // 2) // step):
        timestamp = slot * step
        rates: dict[tuple[str, int], tuple[int, int]] = {}
        totals: dict[str, list[int]] = {}
        for elapsed, operation, member, values in batch:
            distance = abs(elapsed - timestamp)
            shifted |= distance != 0
            if kind == "clat_hist":
                if operation not in totals:
                    totals[operation] = values
                else:
                    bins = totals[operation]
                    for index, count in enumerate(values):
                        bins[index] += count
            else:
                key = (operation, member)
                if key not in rates or distance < rates[key][0]:
                    rates[key] = (distance, values[0])
        for (operation, _), (_, value) in rates.items():
            totals.setdefault(operation, [0])[0] += value
        for operation, values in totals.items():
            yield timestamp, operation, 0, values
    if shifted:
        warnings.append("Group totals are approximate. Samples were aligned to the nearest window.")


def _rows(samples: Iterator[Sample], kind: str, interval: float) -> Iterator[dict[str, object]]:
    previous: dict[str, float] = {}
    for stamp, operation, _, values in samples:
        elapsed = stamp / 1e9
        row = {"operation": operation, "metric": kind}
        last = previous.get(operation)
        if last is not None and elapsed - last > 1.5 * interval:
            yield {**row, "time": last + interval}
        if kind == "clat_hist":
            metrics = _percentiles(values)
        elif kind == "bw":
            metrics = {"bandwidth_bytes_per_second": values[0] * 1024}
        else:
            metrics = {"iops": values[0]}
        yield {**row, "time": elapsed, **metrics}
        previous[operation] = elapsed


def timeline(source: LogRef[TextRecord], group: FioGroup, label: str) -> Dataset:
    interval = source.metadata.interval_seconds
    origin = source.metadata.time_origin
    if not interval or origin is None or origin.domain != "target_monotonic":
        raise ValueError("fio interval logs require target monotonic time and interval")
    rows = []
    warnings = []
    for kind in LOG_KINDS:
        streams = []
        for member in group.members:
            path = source.path.with_name(f"fio_{kind}.{member}.log")
            if not source.complete and not path.exists():
                warnings.append(f"Missing partial fio log: {path.name}")
            elif not path.stat().st_size:
                warnings.append(f"No windows recorded in {path.name}")
            else:
                streams.append(_samples(path, kind, member, origin.value_ns))
        samples = merge(*streams, key=lambda sample: sample[0])
        if group.count > 1:
            samples = _aggregate(samples, kind, round(interval * 1e9), warnings)
        rows.extend(_rows(samples, kind, interval))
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
    identity = (
        {"group_id": group.group_id, "member_count": group.count}
        if group.grouped
        else {"job": group.name, "job_index": group.first}
    )
    for row in rows:
        row.update(identity)
        for key in units:
            row.setdefault(key, float("nan"))
    data = dataset(
        f"fio · {label}", rows, units=units, warnings=tuple(dict.fromkeys(warnings)), source=source
    )
    columns = (*identity, "operation", "metric", *units)
    return replace(stable_empty(data, columns, units), charts=charts)
