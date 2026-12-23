"""Repeat a finite Linux command with independent logs and one combined report."""

import argparse
import asyncio
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from vsm.action.launch import Launch
from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(
    output: Path,
    *,
    command: tuple[str, ...],
    repetitions: int,
    binaries: BinaryProvider | None = None,
) -> Path:
    report = output / "trials.html"
    output.mkdir(parents=True, exist_ok=False)
    combined = []
    for trial in range(1, repetitions + 1):
        async with Run(output / f"trial-{trial}", binaries=binaries) as run:
            device = await run.connect(Host())
            async with device.use(ProcStat(interval=250)) as cpu:
                await device.do(Launch(argv=command))
            datasets = await process(CpuProcessor(), cpu.log, params=Params(selected=("cpu",)))
            for index, data in enumerate(datasets):
                labeled = replace(data, group_label=f"Trial {trial} / {data.group_label}")
                labeled.to_csv(run.output / f"cpu-{index}.csv")
                combined.append(labeled)
    export_charts(combined, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument(
        "--command", required=True, nargs=argparse.REMAINDER, help="Finite argv, last option"
    )
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    if not args.command:
        parser.error("--command requires target argv and must come last")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_repeated-experiment"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(output, command=tuple(args.command), repetitions=args.repetitions, binaries=binaries)
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
