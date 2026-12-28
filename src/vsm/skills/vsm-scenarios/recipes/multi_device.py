"""Compare overlapping Linux CPU measurements on Host and SSH targets."""

import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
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
    report = output / "comparison.html"
    async with Run(output, binaries=binaries) as run:
        local = await run.connect(Host(), label="controller")
        remote = await run.connect(SSH(destination=destination, username=username), label="remote")
        async with local.use(ProcStat()) as local_cpu, remote.use(ProcStat()) as remote_cpu:
            await asyncio.sleep(seconds)
        local_task = run.spawn(process(CpuProcessor(), local_cpu.log, params=Params()))
        remote_task = run.spawn(process(CpuProcessor(), remote_cpu.log, params=Params()))
        export_charts([*(await local_task), *(await remote_task)], report)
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
    output = args.output or Path("runs") / f"{timestamp}_multi-device"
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
