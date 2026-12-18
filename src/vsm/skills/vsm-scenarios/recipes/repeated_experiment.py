"""Repeat a finite Linux command with independent logs and one combined report."""

import argparse
import asyncio
from dataclasses import replace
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
    output: Path, artifacts: Path | None, command: tuple[str, ...], repetitions: int
) -> None:
    if repetitions < 1 or not command:
        raise ValueError("Supply a finite command and a positive repetition count")
    output.mkdir(parents=True, exist_ok=False)
    combined = []
    for trial in range(1, repetitions + 1):
        async with Run(output / f"trial-{trial}", binaries=BinaryProvider(artifacts)) as run:
            device = await run.connect(Host())
            async with device.use(ProcStat(interval=250)) as cpu:
                await device.do(Launch(argv=command))
            datasets = await process(CpuProcessor(), cpu.log, params=Params(selected=("cpu",)))
            for index, data in enumerate(datasets):
                labeled = replace(data, group_label=f"Trial {trial} / {data.group_label}")
                labeled.to_csv(run.output / f"cpu-{index}.csv")
                combined.append(labeled)
    export_charts(combined, output / "trials.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument(
        "--command", required=True, nargs=argparse.REMAINDER, help="Finite argv, last option"
    )
    args = parser.parse_args()
    asyncio.run(main(args.output, args.artifacts, tuple(args.command), args.repetitions))
