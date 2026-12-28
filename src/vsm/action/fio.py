from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from vsm._cleanup import cleanup
from vsm.action._collector import (
    await_ready,
    cancel_task,
    finalize_capture,
    output_ready,
    watch_exit,
)
from vsm.action._interval import validate_interval
from vsm.action._lifecycle import OwnedScope, completed_log
from vsm.action.action import ActionContext
from vsm.action.capture import Capture
from vsm.action.command_collector import CommandCollector
from vsm.clock import TimeOrigin
from vsm.models import Exec, FileOutput, LogRef, Schema, TargetPath
from vsm.util.fio import LOG_NAME, check_files, check_options, groups_for, log_options
from vsm.util.records import TextRecord


@dataclass(frozen=True, kw_only=True)
class Fio(CommandCollector):
    """Run fio and retain its JSON summary and optional job or group time series.

    With interval enabled, group_reporting combines jobs by group. vsm manages bandwidth,
    IOPS and completion histogram logs. Requires fio with alternate clock epochs.
    """

    args: tuple[str, ...] = ()
    #: Job or group bandwidth, IOPS and latency histogram window in ms. None collects only JSON.
    interval: int | None = None
    executable_name: ClassVar[str] = "fio"
    schema_name: ClassVar[str] = "fio"

    def __post_init__(self) -> None:
        if self.interval is None:
            return
        validate_interval(self.interval)
        managed = log_options(self.interval, "")
        for arg in self.args:
            if not arg.startswith("--"):
                continue
            key, _, value = arg[2:].partition("=")
            if key in managed or key in {
                "output",
                "output-format",
                "status-interval",
                "log_unix_epoch",
                "log_window_value",
                "log_max_value",
                "log_compression",
                "disable_bw",
            }:
                raise ValueError(f"fio interval logging controls {key}")
            check_options({key: value}, managed)

    def open(self, ctx: ActionContext) -> AbstractAsyncContextManager[Capture[TextRecord]]:
        return OwnedScope(Fio._open(self, ctx))

    async def run(self, ctx: ActionContext) -> LogRef[TextRecord]:
        return await completed_log(Fio._open(self, ctx))

    @asynccontextmanager
    async def _open(self, ctx: ActionContext) -> AsyncIterator[Capture[TextRecord]]:
        if not self.args:
            raise ValueError("fio workload arguments required")
        binary = await ctx.connection.executable("fio")
        output = ctx.output_path("data.log")
        errors = ctx.output_path("stderr.log")
        directory = None
        origin = None
        options = {}
        if self.interval is not None:
            created = await ctx.connection.run(
                Exec(argv=("mktemp", "-d", str(ctx.connection.tmp_dir / "fio.XXXXXXXX")))
            )
            directory = ctx.connection.path(created.stdout.decode().strip())
            if directory.parent != ctx.connection.tmp_dir or not directory.name.startswith("fio."):
                raise ValueError("unexpected fio log directory")
            options = log_options(self.interval, str(directory / "fio"))
            sample = await ctx.connection.sample_clock()
            origin = TimeOrigin(
                domain="target_monotonic",
                value_ns=sample.monotonic_ns,
                uncertainty_ns=sample.uncertainty_ns + 1_000_000,
            )
        # fio processes --name immediately, so JSON and logging options must precede jobs.
        flags = tuple(f"--{key}={value}" for key, value in options.items())
        output_format = "json,normal" if directory is not None else "json"
        stdout = ctx.output_path("fio_raw.log") if directory is not None else output
        command = Exec(argv=(str(binary), f"--output-format={output_format}", *flags, *self.args))
        c: Capture[TextRecord] = Capture()
        stopping = asyncio.Event()
        async with ctx.connection.launch(
            command, stdout=FileOutput(stdout), stderr=FileOutput(errors)
        ) as proc:
            c.attach(proc)
            wait = asyncio.create_task(proc.wait(check=False))

            async def finish() -> None:
                complete = False
                finished = wait.done()
                try:
                    try:
                        result = await proc.stop()
                        await wait
                    finally:
                        await cancel_task(wait)
                    successful = result.exit_code == 0
                    if directory is not None:
                        # fio may exit successfully after a framework stop signal.
                        successful = successful and finished
                        await _collect_logs(ctx, directory, output, options, successful)
                    complete = successful
                finally:
                    await finalize_capture(
                        c,
                        ctx,
                        output,
                        Schema[TextRecord](name="fio"),
                        complete=complete,
                        interval_ms=self.interval,
                        time_origin=origin,
                    )

            try:
                await await_ready(output_ready(stdout), wait, allow_exit=True)
                ctx.supervise(watch_exit(wait, stopping, allow_exit=True))
                yield c
            finally:
                stopping.set()
                await cleanup(finish())


async def _collect_logs(
    ctx: ActionContext, directory: TargetPath, output: Path, options: dict[str, str], complete: bool
) -> None:
    for path in await ctx.connection.glob(str(directory / "fio_*.log")):
        if path.parent == directory and LOG_NAME.fullmatch(path.name):
            await ctx.connection.pull(path, ctx.output_path(path.name))
    try:
        _split_report(output, options, complete)
    except ValueError, KeyError, FileNotFoundError:
        # A stopped process may leave only a prefix of either report.
        if complete:
            raise


_HEADER = re.compile(r"^(.+): \(groupid=(\d+), jobs=(\d+)\): err=", re.MULTILINE)


def _split_report(output: Path, options: dict[str, str], complete: bool) -> None:
    raw = output.with_name("fio_raw.log").read_text()
    start = re.search(r'^\{\s*"', raw, re.MULTILINE)
    if start is None:
        raise ValueError("missing fio JSON summary in fio_raw.log")
    result, end = json.JSONDecoder().raw_decode(raw, start.start())
    output.write_text(raw[start.start() : end] + "\n")
    check_options(result.get("global options", {}), options)
    for job in result["jobs"]:
        check_options(job.get("job options", {}), options)
    records = [
        {"jobname": name, "groupid": int(group_id), "jobs": int(count)}
        for name, group_id, count in _HEADER.findall(raw, end)
    ]
    groups = groups_for(result, records)
    output.with_name("fio_groups.json").write_text(json.dumps(records, indent=2) + "\n")
    check_files(output.parent, sum(group.count for group in groups), complete=complete)
