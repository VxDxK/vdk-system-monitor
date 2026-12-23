"""Launch a finite Linux command and monitor its pinned process."""

import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from vsm.action.launch import Launch
from vsm.action.pid_stat import PidStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.pid_stat import PidStatProcessor
from vsm.runtime import Run


async def main(
    output: Path, *, command: tuple[str, ...], binaries: BinaryProvider | None = None
) -> Path:
    report = output / "workload.html"
    async with Run(output, binaries=binaries) as run:
        device = await run.connect(Host())
        async with device.use(Launch(argv=command)) as workload:
            selected = await workload.processes()
            async with device.use(PidStat(processes=selected)) as cpu:
                await workload.wait()
        datasets = await process(PidStatProcessor(), cpu.log, params=Params())
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument(
        "--command",
        required=True,
        nargs=argparse.REMAINDER,
        help="Target argv, long enough to sample",
    )
    args = parser.parse_args()
    if not args.command:
        parser.error("--command requires target argv and must come last")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_workload-monitoring"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(main(output, command=tuple(args.command), binaries=binaries))
    print(result.resolve())


if __name__ == "__main__":
    cli()
