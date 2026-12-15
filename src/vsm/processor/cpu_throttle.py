from dataclasses import replace
from pathlib import PurePosixPath
from typing import ClassVar, cast

import pandas as pd

from vsm.chart.chart import Chart
from vsm.chart.line import lines
from vsm.processing import Dataset, Params
from vsm.processor._file import NativeFileProcessor
from vsm.processor._parsing import Event, text, time_of

_COUNTER_TYPES = {"core_throttle_count": "core", "package_throttle_count": "package"}


class CpuThrottleProcessor(NativeFileProcessor):
    """Report thermal throttle counts and per-sample increases by source path."""

    name = "cpu_throttle"
    group_label = "Hardware"
    snapshot_keys: ClassVar[tuple[str, ...]] = ("path",)
    units: ClassVar[dict[str, str]] = {
        "time": "s",
        "throttle_count": "events",
        "throttle_count_delta": "events",
    }

    def parse_event(self, event: Event, params: Params) -> list[dict[str, object]]:
        if event["type"] != "file":
            return []
        path = str(event["path"])
        if params.selected and path not in params.selected:
            return []
        kind = _COUNTER_TYPES.get(PurePosixPath(path).name)
        if kind is None:
            raise ValueError(f"unknown thermal throttle counter: {path}")
        value = text(event).strip()
        if not value.isascii() or not value.isdecimal() or int(value) >= 1 << 64:
            raise ValueError(f"invalid thermal throttle count at {path}: {value!r}")
        return [
            {
                "time": time_of(event),
                "path": path,
                "counter_type": kind,
                "throttle_count": int(value),
            }
        ]

    def finish(self, rows: list[dict[str, object]]) -> list[dict[str, object]]:
        previous: dict[tuple[object, object], int] = {}
        for row in rows:
            key = row["path"], row["observation_epoch"]
            count = cast(int, row["throttle_count"])
            baseline = previous.get(key)
            # A pandas missing value preserves integer values during frame construction.
            row["throttle_count_delta"] = (
                count - baseline if baseline is not None and count >= baseline else pd.NA
            )
            previous[key] = count
        return rows

    def describe(self, data: Dataset) -> Dataset:
        frame = data.frame
        if not frame.empty:
            frame = frame.astype({"throttle_count": "UInt64", "throttle_count_delta": "UInt64"})
        return super().describe(replace(data, frame=frame))

    def charts(self, frame: pd.DataFrame) -> tuple[Chart, ...]:
        if frame.empty:
            return ()
        return tuple(
            chart
            for kind in ("core", "package")
            if frame["counter_type"].eq(kind).any()
            for chart in lines(
                frame,
                f"CPU {kind} thermal throttle events per sample",
                ("throttle_count_delta",),
                ylabel="events",
                group_by=("path", "observation_epoch"),
                where=(("counter_type", kind),),
                integer_y=True,
                step=True,
            )
        )
