from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from vsm.action._sensor_sources import explicit_sensor_files, sensor_files
from vsm.action.action import ActionContext
from vsm.action.poll_files import PollFiles
from vsm.connection.connection import Connection
from vsm.models import CollectionSourcesUnavailable, TargetPath
from vsm.util.records import FileRecord


@dataclass(frozen=True, kw_only=True)
class Temperature(PollFiles[FileRecord]):
    """Sample Linux thermal zones and CPU hwmon temperatures by default."""

    #: Target sensor paths or globs. Empty discovers thermal zones and CPU hwmon sensors.
    paths: tuple[str, ...] = ()
    schema_name: ClassVar[str] = "temperature"

    async def arguments(self, ctx: ActionContext) -> tuple[str, ...]:
        connection = ctx.connection
        paths = dict.fromkeys(
            await explicit_sensor_files(connection, self.paths)
            if self.paths
            else await self._discover(connection)
        )
        if not paths:
            raise CollectionSourcesUnavailable("no matching thermal sources")
        for path in tuple(paths):
            for extra in await connection.glob(str(path.parent / "type")):
                paths[extra] = None
        return tuple(arg for path in paths for arg in ("--path", str(path)))

    @staticmethod
    async def _discover(connection: Connection) -> tuple[TargetPath, ...]:
        temperatures = list(
            await sensor_files(connection, "/sys/class/thermal/thermal_zone*", "temp")
        )
        for hwmon in await connection.glob("/sys/class/hwmon/hwmon*"):
            inputs = await connection.glob(str(hwmon / "temp*_input"))
            if inputs and (await connection.read_bytes(hwmon / "name")).strip() in (
                b"coretemp",
                b"k10temp",
            ):
                temperatures.extend(inputs)
        return tuple(temperatures)
