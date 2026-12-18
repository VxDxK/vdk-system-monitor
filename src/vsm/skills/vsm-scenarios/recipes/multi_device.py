"""Compare overlapping Linux CPU measurements on Host and SSH targets."""

import argparse
import asyncio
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
    output: Path, artifacts: Path | None, seconds: float, destination: str, username: str | None
) -> None:
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        local = await run.connect(Host(), label="controller")
        remote = await run.connect(SSH(destination=destination, username=username), label="remote")
        async with local.use(ProcStat()) as local_cpu, remote.use(ProcStat()) as remote_cpu:
            await asyncio.sleep(seconds)
        local_task = run.spawn(process(CpuProcessor(), local_cpu.log, params=Params()))
        remote_task = run.spawn(process(CpuProcessor(), remote_cpu.log, params=Params()))
        export_charts([*(await local_task), *(await remote_task)], output / "comparison.html")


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
