"""Collect Linux Host CPU usage for ten seconds by default and print the HTML report path."""

import argparse
import asyncio
import sys
from pathlib import Path

from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(output: Path, artifacts: Path | None, seconds: float) -> None:
    report = output / "cpu.html"
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        print("Connecting to Host", file=sys.stderr, flush=True)
        device = await run.connect(Host())
        async with device.use(ProcStat(interval=250)) as cpu:
            print(f"Sampling CPU for {seconds:g} seconds", file=sys.stderr, flush=True)
            await asyncio.sleep(seconds)
        print("Processing CPU data and exporting HTML", file=sys.stderr, flush=True)
        datasets = await process(CpuProcessor(), cpu.log, params=Params())
        export_charts(datasets, report, title=f"CPU usage ({seconds:g} seconds)")
    print(report.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh run output path")
    parser.add_argument("--artifacts", type=Path, help="Native bundle directory")
    parser.add_argument("--seconds", type=float, default=10.0)
    args = parser.parse_args()
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    asyncio.run(main(args.output, args.artifacts, args.seconds))
