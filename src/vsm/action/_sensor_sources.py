"""Resolve sensor files behind Linux sysfs class symlinks."""

from pathlib import PurePosixPath

from vsm.connection.connection import Connection
from vsm.models import TargetPath


async def sensor_files(
    connection: Connection, directory: str, filename: str
) -> tuple[TargetPath, ...]:
    # SFTP glob does not descend through symlinks matched by a wildcard.
    return tuple(
        [
            path
            for entry in await connection.glob(directory)
            for path in await connection.glob(str(entry / filename))
        ]
    )


async def explicit_sensor_files(
    connection: Connection, patterns: tuple[str, ...]
) -> tuple[TargetPath, ...]:
    paths = []
    for pattern in patterns:
        source = PurePosixPath(pattern)
        directory = str(source.parent)
        if any(char in directory for char in "*?["):
            paths.extend(await sensor_files(connection, directory, source.name))
        else:
            paths.extend(await connection.glob(pattern))
    return tuple(dict.fromkeys(paths))
