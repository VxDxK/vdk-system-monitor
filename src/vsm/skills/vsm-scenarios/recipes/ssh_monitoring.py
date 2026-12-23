"""Collect Linux CPU utilization over SSH with host-key verification."""

import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.ssh import SSH
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(
    output: Path,
    *,
    seconds: float,
    destination: str,
    username: str | None,
    binaries: BinaryProvider | None = None,
) -> Path:
    report = output / "charts.html"
    async with Run(output, binaries=binaries) as run:
        device = await run.connect(SSH(destination=destination, username=username))
        async with device.use(ProcStat(interval=250)) as cpu:
            await asyncio.sleep(seconds)
        datasets = await process(CpuProcessor(), cpu.log, params=Params())
        for index, dataset in enumerate(datasets):
            dataset.to_csv(output / f"cpu-{index}.csv")
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--destination", required=True, help="SSH host")
    parser.add_argument("--username")
    args = parser.parse_args()
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_ssh-monitoring"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(
            output,
            seconds=args.seconds,
            destination=args.destination,
            username=args.username,
            binaries=binaries,
        )
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
