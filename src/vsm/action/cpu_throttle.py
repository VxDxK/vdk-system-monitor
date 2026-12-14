from dataclasses import dataclass
from typing import ClassVar

from vsm.action.action import ActionContext
from vsm.action.poll_files import PollFiles
from vsm.models import CollectionSourcesUnavailable
from vsm.util.records import FileRecord


@dataclass(frozen=True, kw_only=True)
class CpuThrottle(PollFiles[FileRecord]):
    """Sample cumulative Linux Intel core and package thermal throttle counters."""

    paths: tuple[str, ...] = (
        "/sys/devices/system/cpu/cpu*/thermal_throttle/core_throttle_count",
        "/sys/devices/system/cpu/cpu*/thermal_throttle/package_throttle_count",
    )
    schema_name: ClassVar[str] = "cpu_throttle"

    async def arguments(self, ctx: ActionContext) -> tuple[str, ...]:
        paths = dict.fromkeys(
            [path for pattern in self.paths for path in await ctx.connection.glob(pattern)]
        )
        if not paths:
            raise CollectionSourcesUnavailable("no matching CPU thermal throttle counters")
        return tuple(arg for path in paths for arg in ("--path", str(path)))
