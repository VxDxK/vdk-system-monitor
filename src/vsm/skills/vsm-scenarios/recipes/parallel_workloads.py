"""Measure two concurrent finite commands on Linux Host. Pass each command as a quoted argv string."""

import argparse
import asyncio
import shlex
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
    output: Path, artifacts: Path | None, first: tuple[str, ...], second: tuple[str, ...]
) -> None:
    if not first or not second:
        raise ValueError("Both commands must be nonempty")
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        device = await run.connect(Host())
        # Join both commands before stopping the collector, including on failure.
        async with device.use(ProcStat()) as cpu, asyncio.TaskGroup() as group:
            for command in (first, second):
                group.create_task(device.do(Launch(argv=command)))
        datasets = await process(CpuProcessor(), cpu.log, params=Params())
        export_charts(datasets, output / "concurrent.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--first", required=True, help='Example: "sleep 3"')
    parser.add_argument("--second", required=True, help='Example: "sleep 4"')
    args = parser.parse_args()
    asyncio.run(
        main(
            args.output,
            args.artifacts,
            tuple(shlex.split(args.first)),
            tuple(shlex.split(args.second)),
        )
    )
