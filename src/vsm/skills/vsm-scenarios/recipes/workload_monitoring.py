"""Launch a finite Linux command and monitor its pinned process."""

import argparse
import asyncio
from pathlib import Path

from vsm.action.launch import Launch
from vsm.action.pid_stat import PidStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.pid_stat import PidStatProcessor
from vsm.runtime import Run


async def main(output: Path, artifacts: Path | None, command: tuple[str, ...]) -> None:
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        device = await run.connect(Host())
        async with device.use(Launch(argv=command)) as workload:
            selected = await workload.processes()
            async with device.use(PidStat(processes=selected)) as cpu:
                await workload.wait()
        datasets = await process(PidStatProcessor(), cpu.log, params=Params())
        export_charts(datasets, output / "workload.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh run output path")
    parser.add_argument("--artifacts", type=Path, help="Native bundle directory")
    parser.add_argument(
        "--command",
        required=True,
        nargs=argparse.REMAINDER,
        help="Target argv, long enough to sample",
    )
    args = parser.parse_args()
    if not args.command:
        parser.error("--command requires target argv and must come last")
    asyncio.run(main(args.output, args.artifacts, tuple(args.command)))
