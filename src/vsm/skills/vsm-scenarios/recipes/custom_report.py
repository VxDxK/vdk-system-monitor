"""Build a configurable HTML report of experiment phases, CPU load and memory on Linux Host."""

import argparse
import asyncio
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
    output: Path, artifacts: Path | None, command: tuple[str, ...], columns: int, static: bool
) -> None:
    options = ExportOptions(
        backend=Backend.MATPLOTLIB if static else Backend.PLOTLY,
        layout=Layout.TABLE,
        columns=columns,
    )
    if not command:
        raise ValueError("Supply a finite workload")
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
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
        export_charts(
            datasets, output / "report.html", options=options, title="CPU and memory by phase"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--columns", type=int, default=2)
    parser.add_argument("--static", action="store_true")
    parser.add_argument(
        "--command", required=True, nargs=argparse.REMAINDER, help="Finite argv, last option"
    )
    args = parser.parse_args()
    asyncio.run(main(args.output, args.artifacts, tuple(args.command), args.columns, args.static))
