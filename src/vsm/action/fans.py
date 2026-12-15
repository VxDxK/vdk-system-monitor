from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from vsm.action._sensor_sources import explicit_sensor_files, sensor_files
from vsm.action.action import ActionContext
from vsm.action.poll_files import PollFiles
from vsm.models import CollectionSourcesUnavailable
from vsm.util.records import FileRecord


@dataclass(frozen=True, kw_only=True)
class Fans(PollFiles[FileRecord]):
    """Sample fan speeds from target hwmon sources."""

    #: Target fan input paths or globs. Empty discovers all hwmon fan inputs.
    paths: tuple[str, ...] = ()
    schema_name: ClassVar[str] = "fans"

    async def arguments(self, ctx: ActionContext) -> tuple[str, ...]:
        connection = ctx.connection
        paths = (
            await explicit_sensor_files(connection, self.paths)
            if self.paths
            else await sensor_files(connection, "/sys/class/hwmon/hwmon*", "fan*_input")
        )
        if not paths:
            raise CollectionSourcesUnavailable("no matching fan speed sources")
        return tuple(arg for path in paths for arg in ("--path", str(path)))
