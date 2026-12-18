"""Shared selection and entity grouping for line, box, and bar charts."""

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from html import escape

import pandas as pd

from vsm.util.labels import label_frame, natural_key, path_suffixes


@dataclass(frozen=True, kw_only=True)
class SeriesChart:
    sparse: bool = False
    additional: bool = False
    label: str
    y: tuple[str, ...]
    x: str | None = "time"
    title: str = ""
    xlabel: str | None = None
    ylabel: str = ""
    group_by: tuple[str, ...] = ()
    exclude: tuple[tuple[str, str], ...] = ()
    where: tuple[tuple[str, str], ...] = ()
    label_column: str | None = "entity_label"
    metric_labels: tuple[tuple[str, str], ...] = ()
    y_range: tuple[float, float] | None = None

    def series(self, frame: pd.DataFrame) -> Iterator[tuple[str, pd.DataFrame, str]]:
        frame = label_frame(frame)
        required = {
            *self.y,
            *self.group_by,
            *(key for key, _ in self.where),
            *(key for key, _ in self.exclude),
        }
        if self.x is not None:
            required.add(self.x)
        if missing := required - set(frame.columns):
            raise ValueError(f"{self.label}: missing chart columns {sorted(missing)}")
        for column, value in self.where:
            frame = frame[frame[column].astype(str) == value]
        for column, value in self.exclude:
            frame = frame[frame[column].astype(str) != value]
        for entity, group in self._groups(frame):
            if self.x is not None:
                group = group.sort_values(self.x, kind="stable")
            for column in self.y:
                values = group.dropna(subset=[column]) if self.sparse else group
                if self.sparse and values[column].isna().all():
                    continue
                metric = dict(self.metric_labels).get(
                    column,
                    column.replace("_per_second", " rate")
                    .replace("_percent", "")
                    .replace("_bytes", "")
                    .replace("_", " "),
                )
                if metric.startswith(("rx ", "tx ")):
                    metric = metric[:2].upper() + metric[2:]
                label = (
                    entity
                    if entity and len(self.y) == 1
                    else f"{entity}: {metric}"
                    if entity
                    else metric
                )
                yield label, values, column

    def _groups(self, frame: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
        """Name and order the raw identity groups remaining after chart selection."""
        groups = (
            frame.groupby(list(self.group_by), sort=False, dropna=False)
            if self.group_by
            else [((), frame)]
        )
        selected: list[tuple[str, pd.DataFrame]] = []
        paths: defaultdict[str, set[str]] = defaultdict(set)
        for key, group in groups:
            keys = key if isinstance(key, tuple) else (key,)
            entity = " / ".join(str(value) for value in keys)
            if self.group_by and self.label_column and self.label_column in group:
                entity = str(group[self.label_column].iloc[0])
                if "path" in self.group_by:
                    paths[entity].add(str(group["path"].iloc[0]))
            selected.append((entity, group))

        suffixes = {
            label: path_suffixes(values) for label, values in paths.items() if len(values) > 1
        }
        named: list[tuple[str, pd.DataFrame]] = []
        for entity, group in selected:
            if entity in suffixes:
                suffix = suffixes[entity][str(group["path"].iloc[0])]
                entity = suffix if suffix.endswith(f"/{entity}") else f"{entity} [{suffix}]"
            named.append((entity, group))

        if "observation_epoch" in self.group_by:
            counts = Counter(name for name, _ in named)
            for i, (name, group) in enumerate(named):
                if counts[name] > 1:
                    epoch = group["observation_epoch"].iloc[0]
                    named[i] = (f"{name} [epoch {epoch}]", group)
        if any(c.isdecimal() for name, _ in named for c in name):
            named.sort(key=lambda item: natural_key(item[0]))
        return named

    def hover_text(self, frame: pd.DataFrame) -> list[str]:
        keys = [key for key in self.group_by if key in frame]
        return (
            [
                "<br>".join(
                    f"{escape(key)}: {escape(str(value))}"
                    for key, value in zip(keys, values, strict=True)
                )
                for values in frame[keys].itertuples(index=False, name=None)
            ]
            if keys
            else [""] * len(frame)
        )

    @property
    def x_label(self) -> str:
        return (
            self.xlabel
            if self.xlabel is not None
            else ("Time (s)" if self.x == "time" else self.x or "")
        )
