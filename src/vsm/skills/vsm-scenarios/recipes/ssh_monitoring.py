"""Collect Linux CPU utilization over SSH with host-key verification."""

import argparse
import asyncio
from pathlib import Path

from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.ssh import SSH
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(
    output: Path, artifacts: Path | None, seconds: float, destination: str, username: str | None
) -> None:
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        device = await run.connect(SSH(destination=destination, username=username))
        async with device.use(ProcStat(interval=250)) as cpu:
            await asyncio.sleep(seconds)
        datasets = await process(CpuProcessor(), cpu.log, params=Params())
        for index, dataset in enumerate(datasets):
            dataset.to_csv(output / f"cpu-{index}.csv")
        export_charts(datasets, output / "charts.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh run output path")
    parser.add_argument("--artifacts", type=Path, help="Native bundle directory")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--destination", required=True, help="SSH host")
    parser.add_argument("--username")
    args = parser.parse_args()
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    asyncio.run(main(args.output, args.artifacts, args.seconds, args.destination, args.username))
