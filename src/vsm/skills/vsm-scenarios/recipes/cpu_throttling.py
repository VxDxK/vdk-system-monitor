"""Observe CPU frequency and thermal throttling during a bounded stress-ng workload."""

import argparse
import asyncio
import sys
from contextlib import AsyncExitStack
from datetime import datetime
from pathlib import Path

from vsm.action.action import ResourceAction
from vsm.action.capture import Capture
from vsm.action.cpu_freq import CpuFreq
from vsm.action.cpu_throttle import CpuThrottle
from vsm.action.proc_stat import ProcStat
from vsm.action.stress_ng import StressNg
from vsm.action.temperature import Temperature
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.connection.ssh import SSH
from vsm.models import CollectionSourcesUnavailable
from vsm.output.charts import export_charts
from vsm.output.phases import phase_dataset
from vsm.processing import Params, process
from vsm.processor.cpu_freq import CpuFreqProcessor
from vsm.processor.cpu_throttle import CpuThrottleProcessor
from vsm.processor.proc_stat import CpuProcessor
from vsm.processor.temperature import TemperatureProcessor
from vsm.runtime import Device, Run


async def optional[Record](
    stack: AsyncExitStack, device: Device, action: ResourceAction[Capture[Record]]
) -> Capture[Record] | None:
    try:
        return await stack.enter_async_context(device.use(action))
    except CollectionSourcesUnavailable as error:
        print(f"{type(action).__name__} unavailable: {error}", file=sys.stderr)
        return None


async def main(
    output: Path, *, duration: int, ssh_host: str | None, binaries: BinaryProvider | None = None
) -> Path:
    report = output / "thermal.html"
    async with Run(output, binaries=binaries) as run:
        device = await run.connect(SSH(destination=ssh_host) if ssh_host else Host())
        async with AsyncExitStack() as stack:
            cpu = await stack.enter_async_context(device.use(ProcStat(interval=100)))
            freq = await optional(stack, device, CpuFreq(interval=100))
            temperature = await optional(stack, device, Temperature(interval=100))
            throttle = await optional(stack, device, CpuThrottle(interval=100))
            run.set_phase("Baseline")
            await asyncio.sleep(5)
            run.set_phase("Stress")
            await device.do(StressNg(args=("--cpu", "1", "--timeout", f"{duration}s")))
            run.set_phase("Recovery")
            await asyncio.sleep(5)
            run.clear_phase()
        params = Params()
        datasets = [phase_dataset(run.phase_intervals)]
        datasets.extend(await process(CpuProcessor(), cpu.log, params=params))
        if freq is not None:
            datasets.extend(await process(CpuFreqProcessor(), freq.log, params=params))
        if temperature is not None:
            datasets.extend(await process(TemperatureProcessor(), temperature.log, params=params))
        if throttle is not None:
            datasets.extend(await process(CpuThrottleProcessor(), throttle.log, params=params))
        for index, data in enumerate(datasets):
            data.to_csv(output / f"thermal-{index}.csv")
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--duration", type=int, required=True, help="Stress duration in seconds")
    parser.add_argument("--ssh-host", help="Target where stress-ng is installed (default: Host)")
    args = parser.parse_args()
    if args.duration < 1:
        parser.error("--duration must be positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_cpu-throttling"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(output, duration=args.duration, ssh_host=args.ssh_host, binaries=binaries)
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
