"""Measure CPU load and thermal throttling on a Linux Host or SSH target.

Requires built native artifacts and stress-ng installed on the target.
"""

import argparse
import asyncio
import getpass
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path

from vsm.action.action import ResourceAction
from vsm.action.capture import Capture
from vsm.action.cpu_freq import CpuFreq
from vsm.action.cpu_throttle import CpuThrottle
from vsm.action.fans import Fans
from vsm.action.proc_stat import ProcStat
from vsm.action.stress_ng import StressNg
from vsm.action.temperature import Temperature
from vsm.connection.connection import ConnectionBackend
from vsm.connection.host import Host
from vsm.connection.ssh import SSH
from vsm.models import CollectionSourcesUnavailable
from vsm.output.charts import export_charts
from vsm.output.phases import phase_dataset
from vsm.processing import Params, process
from vsm.processor.cpu_freq import CpuFreqProcessor
from vsm.processor.cpu_throttle import CpuThrottleProcessor
from vsm.processor.fans import FansProcessor
from vsm.processor.proc_stat import CpuProcessor
from vsm.processor.temperature import TemperatureProcessor
from vsm.runtime import Device, Run
from vsm.util.cpu import available_cpu_count

ROOT = Path(__file__).resolve().parents[1]


async def optional_capture[Record](
    stack: AsyncExitStack, device: Device, action: ResourceAction[Capture[Record]]
) -> Capture[Record] | None:
    try:
        return await stack.enter_async_context(device.use(action))
    except CollectionSourcesUnavailable as error:
        print(f"{type(action).__name__} unavailable: {error}", file=sys.stderr)
        return None


async def main(
    backend: ConnectionBackend,
    *,
    duration: int,
    baseline: int,
    cooldown: int,
    jobs: int = 0,
) -> Path:
    if jobs < 0:
        raise ValueError("jobs must be nonnegative")
    output = ROOT / "runs" / f"cpu-throttling-{time.time_ns()}"
    async with Run(output) as run:
        device = await run.connect(backend)
        await device.connection.executable("stress-ng")
        workers = jobs if jobs else await available_cpu_count(device.connection)
        workload = StressNg(
            args=("--cpu", str(workers), "--timeout", f"{duration}s", "--metrics-brief")
        )
        async with AsyncExitStack() as stack:
            cpu = await stack.enter_async_context(device.use(ProcStat()))
            frequency = await optional_capture(stack, device, CpuFreq())
            temperature = await optional_capture(stack, device, Temperature())
            throttle = await optional_capture(stack, device, CpuThrottle())
            cooling = await optional_capture(stack, device, Fans())

            if baseline:
                run.set_phase("Baseline")
                await asyncio.sleep(baseline)
            run.set_phase("Stress command")
            await device.do(workload)
            if cooldown:
                run.set_phase("Cooldown")
                await asyncio.sleep(cooldown)
            run.clear_phase()

        params = Params()
        processing_tasks = [run.spawn(process(CpuProcessor(), cpu.log, params=params))]
        if frequency is not None:
            processing_tasks.append(
                run.spawn(process(CpuFreqProcessor(), frequency.log, params=params))
            )
        if temperature is not None:
            processing_tasks.append(
                run.spawn(process(TemperatureProcessor(), temperature.log, params=params))
            )
        if throttle is not None:
            processing_tasks.append(
                run.spawn(process(CpuThrottleProcessor(), throttle.log, params=params))
            )
        if cooling is not None:
            processing_tasks.append(run.spawn(process(FansProcessor(), cooling.log, params=params)))

        datasets = [phase_dataset(run.phase_intervals)]
        for task in processing_tasks:
            datasets.extend(await task)
        for index, data in enumerate(datasets):
            data.to_csv(output / f"{index:02d}-{data.data_label}.csv")
        export_charts(datasets, output / "charts.html", title="CPU workload and thermal throttling")
    return output


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", required=True, type=int, help="stress-ng duration in seconds")
    parser.add_argument("--jobs", type=int, default=0, help="CPU workers (default: 0, auto)")
    parser.add_argument("--baseline", type=int, default=10, help="baseline seconds (default: 10)")
    parser.add_argument("--cooldown", type=int, default=10, help="cooldown seconds (default: 10)")
    parser.add_argument("--ssh-host", help="Linux SSH target (default: local Host)")
    parser.add_argument("--ssh-user")
    parser.add_argument("--ssh-port", type=int)
    auth = parser.add_mutually_exclusive_group()
    auth.add_argument("--ssh-key", type=Path, help="controller path to a private key")
    auth.add_argument("--ssh-password", action="store_true", help="prompt for the SSH password")
    args = parser.parse_args()
    if args.duration < 1:
        parser.error("--duration must be positive")
    if args.jobs < 0:
        parser.error("--jobs must be nonnegative")
    if args.baseline < 0 or args.cooldown < 0:
        parser.error("--baseline and --cooldown must be nonnegative")
    if args.ssh_port is not None and not 1 <= args.ssh_port <= 65535:
        parser.error("--ssh-port must be in 1..65535")

    backend: ConnectionBackend = Host()
    if args.ssh_host:
        backend = SSH(
            destination=args.ssh_host,
            username=args.ssh_user,
            port=args.ssh_port or 22,
            password=getpass.getpass("SSH password: ") if args.ssh_password else None,
            client_keys=(args.ssh_key.expanduser(),) if args.ssh_key else (),
        )
    elif (
        any(value is not None for value in (args.ssh_user, args.ssh_port, args.ssh_key))
        or args.ssh_password
    ):
        parser.error("SSH options require --ssh-host")
    output = asyncio.run(
        main(
            backend,
            duration=args.duration,
            baseline=args.baseline,
            cooldown=args.cooldown,
            jobs=args.jobs,
        )
    )
    print(output)


if __name__ == "__main__":
    cli()
