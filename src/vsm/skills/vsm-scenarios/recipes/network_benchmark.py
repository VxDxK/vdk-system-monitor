"""Measure iperf3 throughput from Linux Host to an authorized SSH target."""

import argparse
import asyncio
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
    artifacts: Path | None,
    destination: str,
    username: str | None,
    address: str,
    port: int,
    duration: int,
) -> None:
    async with Run(output, binaries=BinaryProvider(artifacts)) as run:
        server = await run.connect(SSH(destination=destination, username=username))
        client = await run.connect(Host())
        async with server.use(Iperf(server=True, port=port)):
            log = await client.do(Iperf(host=address, port=port, duration=duration))
        datasets = await process(IperfProcessor(), log, params=Params())
        export_charts(datasets, output / "throughput.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Fresh run output path")
    parser.add_argument("--artifacts", type=Path, help="Native bundle directory")
    parser.add_argument("--destination", required=True, help="SSH host")
    parser.add_argument("--username")
    parser.add_argument("--address", required=True, help="Server address reachable from the client")
    parser.add_argument("--port", type=int, default=5201, help="Free port on server")
    parser.add_argument("--duration", type=int, default=5, help="Seconds")
    args = parser.parse_args()
    asyncio.run(
        main(
            args.output,
            args.artifacts,
            args.destination,
            args.username,
            args.address,
            args.port,
            args.duration,
        )
    )
