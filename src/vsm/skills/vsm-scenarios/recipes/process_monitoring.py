"""Record CPU and I/O for a process selection discovered on Linux Host."""

import argparse
import asyncio
import os
from datetime import datetime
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


async def main(
    output: Path, *, seconds: float, pattern: str, binaries: BinaryProvider | None = None
) -> Path:
    report = output / "processes.html"
    if not pattern.strip():
        raise ValueError("Supply a non-empty process pattern")
    async with Run(output, binaries=binaries) as run:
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
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--pattern", required=True, help="Process command-line substring")
    args = parser.parse_args()
    if not args.pattern.strip():
        parser.error("--pattern must be non-empty")
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_process-monitoring"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(output, seconds=args.seconds, pattern=args.pattern, binaries=binaries)
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
