"""Collect Linux Host CPU usage for ten seconds by default and print the HTML report path."""

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(output: Path, *, seconds: float, binaries: BinaryProvider | None = None) -> Path:
    report = output / "cpu.html"
    async with Run(output, binaries=binaries) as run:
        print("Connecting to Host", file=sys.stderr, flush=True)
        device = await run.connect(Host())
        async with device.use(ProcStat(interval=250)) as cpu:
            print(f"Sampling CPU for {seconds:g} seconds", file=sys.stderr, flush=True)
            await asyncio.sleep(seconds)
        print("Processing CPU data and exporting HTML", file=sys.stderr, flush=True)
        datasets = await process(CpuProcessor(), cpu.log, params=Params())
        export_charts(datasets, report, title=f"CPU usage ({seconds:g} seconds)")
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--seconds", type=float, default=10.0)
    args = parser.parse_args()
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_cpu-html"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(main(output, seconds=args.seconds, binaries=binaries))
    print(result.resolve())


if __name__ == "__main__":
    cli()
