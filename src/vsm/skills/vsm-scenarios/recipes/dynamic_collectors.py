"""Collect required CPU measurements plus selected optional hardware sensors."""

import argparse
import asyncio
import sys
from contextlib import AsyncExitStack
from datetime import datetime
from pathlib import Path

from vsm.action.cpu_freq import CpuFreq
from vsm.action.proc_stat import ProcStat
from vsm.action.temperature import Temperature
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.models import CollectionSourcesUnavailable
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.cpu_freq import CpuFreqProcessor
from vsm.processor.proc_stat import CpuProcessor
from vsm.processor.temperature import TemperatureProcessor
from vsm.runtime import Run


async def main(
    output: Path,
    *,
    seconds: float,
    frequency: bool,
    thermal: bool,
    binaries: BinaryProvider | None = None,
) -> Path:
    report = output / "sensors.html"
    sensors = []
    if frequency:
        sensors.append((CpuFreq(), CpuFreqProcessor()))
    if thermal:
        sensors.append((Temperature(), TemperatureProcessor()))
    async with Run(output, binaries=binaries) as run:
        device = await run.connect(Host())
        async with AsyncExitStack() as stack:
            cpu = await stack.enter_async_context(device.use(ProcStat()))
            captures = [(cpu, CpuProcessor())]
            for sensor, processor in sensors:
                try:
                    capture = await stack.enter_async_context(device.use(sensor))
                except CollectionSourcesUnavailable as error:
                    print(f"{type(sensor).__name__} unavailable: {error}", file=sys.stderr)
                    continue
                captures.append((capture, processor))
            await asyncio.sleep(seconds)
        datasets = []
        for capture, processor in captures:
            datasets.extend(await process(processor, capture.log, params=Params()))
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--frequency", action="store_true")
    parser.add_argument("--thermal", action="store_true")
    args = parser.parse_args()
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_dynamic-collectors"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(
            output,
            seconds=args.seconds,
            frequency=args.frequency,
            thermal=args.thermal,
            binaries=binaries,
        )
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
