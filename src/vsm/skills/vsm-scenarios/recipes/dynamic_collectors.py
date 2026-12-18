"""Collect required CPU measurements plus selected optional hardware sensors."""

import argparse
import asyncio
from contextlib import AsyncExitStack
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
    output: Path, artifacts: Path | None, seconds: float, frequency: bool, thermal: bool
) -> None:
    if not 0 < seconds < float("inf"):
        raise ValueError("Supply a finite positive observation window")
    sensors = []
    if frequency:
        sensors.append((CpuFreq(), CpuFreqProcessor()))
    if thermal:
        sensors.append((Temperature(), TemperatureProcessor()))
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        device = await run.connect(Host())
        async with AsyncExitStack() as stack:
            cpu = await stack.enter_async_context(device.use(ProcStat()))
            captures = [(cpu, CpuProcessor())]
            for sensor, processor in sensors:
                try:
                    capture = await stack.enter_async_context(device.use(sensor))
                except CollectionSourcesUnavailable as error:
                    print(f"{type(sensor).__name__} unavailable: {error}")
                    continue
                captures.append((capture, processor))
            await asyncio.sleep(seconds)
        datasets = []
        for capture, processor in captures:
            datasets.extend(await process(processor, capture.log, params=Params()))
        export_charts(datasets, output / "sensors.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--frequency", action="store_true")
    parser.add_argument("--thermal", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.output, args.artifacts, args.seconds, args.frequency, args.thermal))
