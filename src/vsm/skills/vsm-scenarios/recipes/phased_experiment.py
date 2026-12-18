"""Track baseline, finite workload, and recovery in a single CPU timeline."""

import argparse
import asyncio
from pathlib import Path

from vsm.action.launch import Launch
from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import export_charts
from vsm.output.phases import phase_dataset
from vsm.processing import Params, process
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(
    output: Path, artifacts: Path | None, seconds: float, command: tuple[str, ...]
) -> None:
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        device = await run.connect(Host())
        async with device.use(ProcStat()) as cpu:
            run.set_phase("Baseline")
            await asyncio.sleep(seconds)
            run.set_phase("Workload")
            await device.do(Launch(argv=command))
            run.set_phase("Recovery")
            await asyncio.sleep(seconds)
            run.clear_phase()
        datasets = [
            phase_dataset(run.phase_intervals),
            *(await process(CpuProcessor(), cpu.log, params=Params())),
        ]
        for index, dataset in enumerate(datasets):
            dataset.to_csv(output / f"phase-run-{index}.csv")
        export_charts(datasets, output / "phases.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh run output path")
    parser.add_argument("--artifacts", type=Path, help="Native bundle directory")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument(
        "--command", required=True, nargs=argparse.REMAINDER, help="Finite target argv"
    )
    args = parser.parse_args()
    if not args.command:
        parser.error("--command requires target argv and must come last")
    if not 0 < args.seconds < float("inf"):
        parser.error("--seconds must be finite and positive")
    asyncio.run(main(args.output, args.artifacts, args.seconds, tuple(args.command)))
