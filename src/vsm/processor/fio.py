from __future__ import annotations

import json
from dataclasses import replace
from typing import ClassVar

import pandas as pd

from vsm.chart.bar import Bar
from vsm.chart.chart import Chart
from vsm.chart.table import Table
from vsm.models import LogRef
from vsm.processing import Column, Dataset, Params
from vsm.processor._fio_logs import timeline
from vsm.processor._text import TextProcessor
from vsm.util.fio import read_groups
from vsm.util.records import TextRecord


class FioProcessor(TextProcessor):
    """Decode fio JSON bandwidth, operations and latency benchmark results."""

    name = "fio"

    def process(self, source: LogRef[TextRecord], *, params: Params) -> tuple[Dataset, ...]:
        """Return the summary followed by one timeline per job or reporting group when interval is set."""
        (summary,) = super().process(source, params=params)
        if source.metadata.interval_seconds is None:
            return (summary,)
        groups = read_groups(source.path, complete=source.complete)
        frame = summary.frame
        labels = frame.drop_duplicates("job_index").job_label.tolist()
        if len(labels) != len(groups):
            raise ValueError("fio summary has missing job statistics")
        if any(group.grouped for group in groups):
            labels = [
                group.label if group.grouped else label
                for group, label in zip(groups, labels, strict=True)
            ]
            frame = frame.copy()
            frame["job_label"] = [labels[i - 1] for i in frame.job_index]
            frame["group_id"] = [groups[i - 1].group_id for i in frame.job_index]
            frame["member_count"] = [groups[i - 1].count for i in frame.job_index]
            summary = replace(
                summary,
                frame=frame,
                charts=self.charts(frame),
                columns=(*summary.columns, Column(name="group_id"), Column(name="member_count")),
            )
        timelines = [
            timeline(source, group, label) for group, label in zip(groups, labels, strict=True)
        ]
        return (summary, *timelines)

    def parse(self, data: str, params: Params) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        value = json.loads(data)
        names = {job["jobname"] for job in value["jobs"]}
        for index, job in enumerate(value["jobs"], 1):
            name = job["jobname"]
            label = name if len(names) == len(value["jobs"]) else f"{name} [#{index}]"
            for operation in ("read", "write", "trim"):
                counters = job.get(operation, {})
                if counters:
                    rows.append(
                        {
                            "job": name,
                            "job_index": index,
                            "job_label": label,
                            "operation": operation,
                            "io_bytes": counters.get("io_bytes"),
                            "bandwidth_bytes_per_second": counters.get(
                                "bw_bytes", float(counters.get("bw", 0)) * 1024
                            ),
                            "iops": counters.get("iops"),
                        }
                    )
        return rows

    units: ClassVar[dict[str, str]] = {
        "io_bytes": "B",
        "bandwidth_bytes_per_second": "B/s",
        "iops": "operations/s",
    }

    def charts(self, frame: pd.DataFrame) -> tuple[Chart, ...]:
        grouped = "group_id" in frame
        identity = ("group_id", "member_count", "job_label") if grouped else ("job_index", "job")
        return (Table(label="Fio results", columns=(*identity, "operation", *self.units)),) + tuple(
            Bar(
                additional=True,
                label=label,
                x="job_label",
                xlabel="Group" if grouped else "Job",
                y=(column,),
                ylabel=unit,
                group_by=("operation",),
            )
            for label, column, unit in (
                ("Fio throughput", "bandwidth_bytes_per_second", "B/s"),
                ("Fio operations", "iops", "operations/s"),
                ("Fio transferred bytes", "io_bytes", "B"),
            )
        )
