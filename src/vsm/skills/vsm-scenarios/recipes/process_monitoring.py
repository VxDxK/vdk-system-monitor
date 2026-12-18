"""Record CPU and I/O for a process selection discovered on Linux Host."""

import argparse
import asyncio
import os
from pathlib import Path

from vsm.action.pid_stat import PidStat
from vsm.action.process_io import ProcessIo
from vsm.action.scan_processes import ScanProcesses
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.models import ProcessSet
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.pid_stat import PidStatProcessor
from vsm.processor.process_io import ProcessIoProcessor
from vsm.runtime import Run


async def main(output: Path, artifacts: Path | None, seconds: float, pattern: str) -> None:
    if not pattern.strip():
        raise ValueError("Supply a non-empty process pattern")
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        device = await run.connect(Host())
        matches = await device.do(ScanProcesses(pattern=pattern))
        # On Host the controller's own --pattern argument also matches.
        selected = ProcessSet(item for item in matches if item.pid != os.getpid())
        if not selected:
            raise RuntimeError(f"No target processes matched {pattern!r}")
        async with (
            device.use(PidStat(processes=selected)) as cpu,
            device.use(ProcessIo(processes=selected)) as io,
        ):
            await asyncio.sleep(seconds)
        datasets = await process(PidStatProcessor(), cpu.log, params=Params())
        datasets.extend(await process(ProcessIoProcessor(), io.log, params=Params()))
        export_charts(datasets, output / "processes.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh run output path")
    parser.add_argument("--artifacts", type=Path, help="Native bundle directory")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--pattern", required=True, help="Process command-line substring")
    args = parser.parse_args()
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    asyncio.run(main(args.output, args.artifacts, args.seconds, args.pattern))
