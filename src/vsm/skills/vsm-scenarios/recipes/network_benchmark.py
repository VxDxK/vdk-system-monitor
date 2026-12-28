"""Measure iperf3 throughput from Linux Host to an authorized SSH target."""

import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from vsm.action.iperf import Iperf
from vsm.binary import BinaryProvider
from vsm.connection.host import Host
from vsm.connection.ssh import SSH
from vsm.output.charts import export_charts
from vsm.processing import Params, process
from vsm.processor.iperf import IperfProcessor
from vsm.runtime import Run


async def main(
    output: Path,
    *,
    destination: str,
    username: str | None,
    address: str,
    port: int,
    duration: int,
    binaries: BinaryProvider | None = None,
) -> Path:
    report = output / "throughput.html"
    async with Run(output, binaries=binaries) as run:
        server = await run.connect(SSH(destination=destination, username=username))
        client = await run.connect(Host())
        async with server.use(Iperf(server=True, port=port)):
            log = await client.do(Iperf(host=address, port=port, duration=duration))
        datasets = await process(IperfProcessor(), log, params=Params())
        export_charts(datasets, report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Override the timestamped runs/ directory")
    parser.add_argument("--artifacts", type=Path, help="Override native bundle discovery")
    parser.add_argument("--destination", required=True, help="SSH host")
    parser.add_argument("--username")
    parser.add_argument("--address", required=True, help="Server address reachable from the client")
    parser.add_argument("--port", type=int, default=5201, help="Free port on server")
    parser.add_argument("--duration", type=int, default=5, help="Seconds")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    if args.duration < 1:
        parser.error("--duration must be positive")
    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")
    output = args.output or Path("runs") / f"{timestamp}_network-benchmark"
    binaries = BinaryProvider(args.artifacts) if args.artifacts else None
    result = asyncio.run(
        main(
            output,
            destination=args.destination,
            username=args.username,
            address=args.address,
            port=args.port,
            duration=args.duration,
            binaries=binaries,
        )
    )
    print(result.resolve())


if __name__ == "__main__":
    cli()
