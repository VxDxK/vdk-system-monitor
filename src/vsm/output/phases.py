"""Export Run phase intervals as a portable dataset and timeline."""

from collections.abc import Iterable

import pandas as pd

from vsm.chart.phase_timeline import PhaseTimeline
from vsm.processing import Column, Dataset
from vsm.runtime import PhaseInterval


def phase_dataset(intervals: Iterable[PhaseInterval]) -> Dataset:
    """Build a phase timeline dataset from completed intervals."""
    columns = (
        Column(name="phase"),
        Column(name="start_utc_ns", unit="ns since Unix epoch (UTC)"),
        Column(name="end_utc_ns", unit="ns since Unix epoch (UTC)"),
        Column(name="duration_seconds", unit="s"),
    )
    return Dataset(
        frame=pd.DataFrame(
            (
                (
                    phase.name,
                    phase.start_utc_ns,
                    phase.end_utc_ns,
                    (phase.end_utc_ns - phase.start_utc_ns) / 1e9,
                )
                for phase in intervals
            ),
            columns=[column.name for column in columns],
        ),
        data_label="phases",
        group_label="Experiment phases",
        columns=columns,
        charts=(PhaseTimeline(),),
    )
