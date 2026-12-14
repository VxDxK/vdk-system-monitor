from dataclasses import dataclass
from datetime import UTC
from datetime import timezone as Timezone
from html import escape

import pandas as pd
import plotly.graph_objects as go
from matplotlib import dates as mdates
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from plotly.colors import qualitative

from vsm.chart._timezone import timezone_label


@dataclass(frozen=True, kw_only=True)
class PhaseTimeline:
    """Draw chronological phase intervals in a single horizontal strip."""

    label: str = "Experiment phases (controller time)"

    def validate_frame(self, frame: pd.DataFrame) -> None:
        if missing := {"phase", "start_utc_ns", "end_utc_ns"} - set(frame.columns):
            raise ValueError(f"{self.label}: missing chart columns {sorted(missing)}")

    def _segments(
        self, frame: pd.DataFrame, zone: Timezone
    ) -> list[tuple[str, pd.Timestamp, pd.Timestamp, float]]:
        self.validate_frame(frame)
        return [
            (
                str(name),
                pd.Timestamp(start, unit="ns", tz=UTC).tz_convert(zone),
                pd.Timestamp(end, unit="ns", tz=UTC).tz_convert(zone),
                (int(end) - int(start)) / 1e9,
            )
            for name, start, end in frame[["phase", "start_utc_ns", "end_utc_ns"]].itertuples(
                index=False, name=None
            )
        ]

    @staticmethod
    def _colors(names: list[str]) -> dict[str, str]:
        palette = qualitative.Plotly
        return {
            name: palette[index % len(palette)] for index, name in enumerate(dict.fromkeys(names))
        }

    def as_plotly(self, frame: pd.DataFrame, *, timezone: Timezone = UTC) -> go.Figure:
        segments = self._segments(frame, timezone)
        names = [name for name, _, _, _ in segments]
        colors = self._colors(names)
        figure = go.Figure(
            go.Bar(
                orientation="h",
                y=[0] * len(segments),
                width=0.72,
                base=[start.tz_localize(None).isoformat() for _, start, _, _ in segments],
                x=[seconds * 1000 for _, _, _, seconds in segments],
                marker_color=[colors[name] for name in names],
                text=[escape(name) for name in names],
                textposition="inside",
                insidetextanchor="middle",
                constraintext="inside",
                customdata=[
                    (start.isoformat(), end.isoformat(), f"{seconds:.6g}")
                    for _, start, end, seconds in segments
                ],
                hovertemplate=(
                    "%{text}<br>Start: %{customdata[0]}<br>End: %{customdata[1]}"
                    "<br>Duration: %{customdata[2]} s<extra></extra>"
                ),
                showlegend=False,
            )
            if segments
            else None
        )
        figure.update_layout(
            title=self.label, barmode="overlay", margin={"t": 18, "b": 48, "l": 12, "r": 12}
        )
        figure.update_xaxes(type="date", title_text=f"Date/time ({timezone_label(timezone)})")
        figure.update_yaxes(visible=False, fixedrange=True, range=(-0.55, 0.55))
        return figure

    def as_matplotlib(self, frame: pd.DataFrame, *, timezone: Timezone = UTC) -> Figure:
        segments = self._segments(frame, timezone)
        colors = self._colors([name for name, _, _, _ in segments])
        figure = Figure(figsize=(8, 2), layout="constrained")
        axes = figure.subplots()
        if segments:
            axes.barh(
                [0] * len(segments),
                [seconds / 86400 for _, _, _, seconds in segments],
                left=[
                    mdates.date2num(start.to_pydatetime(warn=False)) for _, start, _, _ in segments
                ],
                color=[colors[name] for name, _, _, _ in segments],
                height=0.72,
            )
            axes.legend(
                handles=[Patch(color=color, label=name) for name, color in colors.items()],
                loc="upper center",
                bbox_to_anchor=(0.5, 1),
                ncols=min(len(colors), 4),
            )
        axes.xaxis_date(tz=timezone)
        locator = mdates.AutoDateLocator(tz=timezone)
        axes.xaxis.set_major_locator(locator)
        axes.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, tz=timezone))
        axes.set(
            title=self.label,
            xlabel=f"Date/time ({timezone_label(timezone)})",
            yticks=[],
            ylim=(-0.5, 1),
        )
        return figure
