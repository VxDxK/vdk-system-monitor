"""Build a configurable HTML report of experiment phases, CPU load and memory on Linux Host."""

import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from vsm.action.launch import Launch
from vsm.action.meminfo import Meminfo
from vsm.action.proc_stat import ProcStat
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.output.charts import Backend, ExportOptions, Layout, export_charts
from vsm.output.phases import phase_dataset
from vsm.processing import Params, process
from vsm.processor.meminfo import MeminfoProcessor
from vsm.processor.proc_stat import CpuProcessor
from vsm.runtime import Run


async def main(
    output: Path,
    *,
    command: tuple[str, ...],
    columns: int,
    static: bool,
    binaries: BinaryProvider | None = None,
) -> Path:
    report = output / "report.html"
    options = ExportOptions(
        backend=Backend.MATPLOTLIB if static else Backend.PLOTLY,
        layout=Layout.TABLE,
        columns=columns,
    )
    async with Run(output, binaries=binaries) as run:
        device = await run.connect(Host())
        async with device.use(ProcStat()) as cpu, device.use(Meminfo()) as memory:
            run.set_phase("Baseline")
            await asyncio.sleep(2)
            run.set_phase("Workload")
            await device.do(Launch(argv=command))
            run.set_phase("Recovery")
            await asyncio.sleep(2)
            run.clear_phase()
        datasets = [
            phase_dataset(run.phase_intervals),
            *(await process(CpuProcessor(), cpu.log, params=Params())),
            *(await process(MeminfoProcessor(), memory.log, params=Params())),
        ]
        for index, dataset in enumerate(datasets):
            dataset.to_csv(output / f"measurement-{index}.csv")
        export_charts(datasets, report, options=options, title="CPU and memory by phase")
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--columns", type=int, default=2)
    parser.add_argument("--static", action="store_true")
    parser.add_argument(
        "--command", required=True, nargs=argparse.REMAINDER, help="Finite argv, last option"
    )
    args = parser.parse_args()
    if args.columns < 1:
        parser.error("--columns must be positive")
    if not args.command:
        parser.error("--command requires target argv and must come last")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_custom-report"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(
            output,
            command=tuple(args.command),
            columns=args.columns,
            static=args.static,
            binaries=binaries,
        )
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
