"""Measure two concurrent finite commands on Linux Host. Pass each command as a quoted argv string."""

import argparse
import asyncio
import shlex
from datetime import datetime
from pathlib import Path

from vsm.action.launch import Launch
from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(
    output: Path,
    *,
    first: tuple[str, ...],
    second: tuple[str, ...],
    binaries: BinaryProvider | None = None,
) -> Path:
    report = output / "concurrent.html"
    async with Run(output, binaries=binaries) as run:
        device = await run.connect(Host())
        # Join both commands before stopping the collector, including on failure.
        async with device.use(ProcStat()) as cpu, asyncio.TaskGroup() as group:
            for command in (first, second):
                group.create_task(device.do(Launch(argv=command)))
        datasets = await process(CpuProcessor(), cpu.log, params=Params())
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--first", required=True, help='Example: "sleep 3"')
    parser.add_argument("--second", required=True, help='Example: "sleep 4"')
    args = parser.parse_args()
    try:
        first = tuple(shlex.split(args.first))
        second = tuple(shlex.split(args.second))
    except ValueError as error:
        parser.error(str(error))
    if not first or not second:
        parser.error("Both commands must be nonempty")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_parallel-workloads"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(main(output, first=first, second=second, binaries=binaries))
    print(result.resolve())


if __name__ == "__main__":
    cli()
