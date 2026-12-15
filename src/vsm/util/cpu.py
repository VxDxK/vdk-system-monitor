"""CPU availability queries for Linux targets."""

import re

from vsm.connection.connection import Connection
from vsm.models import CapabilityUnavailable, Exec


def _count_cpu_list(value: bytes) -> int:
    value = value.strip()
    if not re.fullmatch(rb"[0-9]+(?:-[0-9]+)?(?:,[0-9]+(?:-[0-9]+)?)*", value):
        raise ValueError(f"invalid Linux CPU list: {value!r}")

    ranges: list[tuple[int, int]] = []
    for item in value.split(b","):
        first, _, last = item.partition(b"-")
        ranges.append((int(first), int(last or first)))

    count = 0
    previous_end = -1
    for start, end in sorted(ranges):
        if start > end or start <= previous_end:
            raise ValueError(f"invalid Linux CPU list: {value!r}")
        count += end - start + 1
        previous_end = end
    return count


async def online_cpu_count(connection: Connection) -> int:
    """Return the number of online logical CPUs reported by the target kernel."""
    path = connection.path("/sys/devices/system/cpu/online")
    try:
        value = await connection.read_bytes(path)
    except FileNotFoundError as error:
        raise CapabilityUnavailable(f"online CPU list unavailable: {path}") from error
    return _count_cpu_list(value)


async def available_cpu_count(connection: Connection) -> int:
    """Count logical CPUs allowed by the affinity of a launched target command."""
    cat = await connection.executable("cat")
    status = await connection.run(Exec(argv=(str(cat), "/proc/self/status")))
    for line in status.stdout.splitlines():
        field, _, value = line.partition(b":")
        if field == b"Cpus_allowed_list":
            return _count_cpu_list(value)
    raise CapabilityUnavailable("Cpus_allowed_list unavailable in target process status")
