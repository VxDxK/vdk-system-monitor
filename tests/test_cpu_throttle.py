import asyncio
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pandas as pd
import test_processors as fixtures
from support import FakeConnection
from support import TestContext as ActionFixture

from vsm.action.cpu_throttle import CpuThrottle
from vsm.action.stress_ng import StressNg
from vsm.connection.connection import BaseConnection
from vsm.models import CapabilityUnavailable, CommandFailed, Completed, Exec
from vsm.processing import Dataset, Params
from vsm.processor.cpu_throttle import CpuThrottleProcessor
from vsm.util.cpu import available_cpu_count, online_cpu_count

CORE = "/sys/devices/system/cpu/cpu0/thermal_throttle/core_throttle_count"
PACKAGE = "/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count"
ONLINE = "/sys/devices/system/cpu/online"


class CpuTargetTests(unittest.IsolatedAsyncioTestCase):
    async def test_throttle_sources_are_resolved_and_deduplicated(self):
        connection = FakeConnection()
        with tempfile.TemporaryDirectory() as output:
            ctx = ActionFixture(connection, output)
            collector = CpuThrottle(paths=(*CpuThrottle().paths, CORE))
            self.assertEqual(await collector.arguments(ctx), ("--path", CORE, "--path", PACKAGE))
            del connection.files[CORE]
            self.assertEqual(await collector.arguments(ctx), ("--path", PACKAGE))
            del connection.files[PACKAGE]
            with self.assertRaises(CapabilityUnavailable):
                await collector.arguments(ctx)

    async def test_cpu_counts_use_distinct_target_sources(self):
        connection = FakeConnection()
        connection.files[ONLINE] = b"0-3,8,10-11\n"
        status = Completed(exit_code=0, stdout=b"Name:\tcat\nCpus_allowed_list:\t2-3,10\n")
        with patch.object(connection, "run", AsyncMock(return_value=status)) as run:
            self.assertEqual(await online_cpu_count(connection), 7)
            self.assertEqual(await available_cpu_count(connection), 3)
            run.assert_awaited_once_with(Exec(argv=("/bin/cat", "/proc/self/status")))

        for value in (b"", b"4-1", b"0-3,2", b"1,"):
            connection.files[ONLINE] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                await online_cpu_count(connection)
        del connection.files[ONLINE]
        with self.assertRaises(CapabilityUnavailable):
            await online_cpu_count(connection)
        with self.assertRaises(CapabilityUnavailable):
            await available_cpu_count(connection)

    async def test_stress_ng_waits_and_preserves_args_and_log_paths(self):
        started = asyncio.Event()
        finish = asyncio.Event()
        closed = asyncio.Event()
        result = Completed(exit_code=0)
        process = AsyncMock()

        async def wait(*, check):
            started.set()
            await finish.wait()
            if check and result.exit_code:
                raise CommandFailed(result)
            return result

        process.wait.side_effect = wait

        @asynccontextmanager
        async def launch(command, *, stdout, stderr):
            self.assertEqual(command.argv, ("/bin/stress-ng", *args))
            self.assertEqual(stdout.path.name, "stdout.log")
            self.assertEqual(stderr.path.name, "stderr.log")
            try:
                yield process
            finally:
                closed.set()

        args = ("--vm", "1", "--vm-bytes", "32M", "--log-file", "/tmp/file with spaces")
        action = StressNg(args=args)
        connection = FakeConnection()
        with tempfile.TemporaryDirectory() as output:
            ctx = ActionFixture(connection, output)
            with (
                patch.object(connection, "run", BaseConnection.run.__get__(connection)),
                patch.object(connection, "launch", launch),
            ):
                task = asyncio.create_task(action.run(ctx))
                await asyncio.wait_for(started.wait(), 1)
                self.assertFalse(task.done())
                finish.set()
                self.assertIs(await task, result)
                self.assertTrue(closed.is_set())

                result = Completed(exit_code=2)
                with self.assertRaises(CommandFailed) as failure:
                    await action.run(ctx)
                self.assertIn("stderr.log", failure.exception.__notes__[0])

                started.clear()
                finish.clear()
                closed.clear()
                task = asyncio.create_task(action.run(ctx))
                await asyncio.wait_for(started.wait(), 1)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(closed.is_set())

            with (
                patch.object(connection, "executable", side_effect=CapabilityUnavailable),
                self.assertRaises(CapabilityUnavailable),
            ):
                await action.run(ctx)


class CpuThrottleProcessorTests(unittest.TestCase):
    def test_exact_deltas_and_no_bridging_through_errors_or_resets(self):
        fixture = fixtures.ProcessorTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        large = (1 << 64) - 2
        records = [
            fixture.file(CORE, str(large)),
            fixture.file(PACKAGE, "12"),
            fixture.file(CORE, str(large + 1), 1),
            fixture.file(PACKAGE, "12", 1),
            {"type": "read_error", "path": CORE, "error": "temporarily unavailable"},
            fixture.file(CORE, "5", 3),
            fixture.file(CORE, "1", 4),
            fixture.file(CORE, "3", 5),
            fixture.file(PACKAGE, "14", 5),
        ]
        log = fixture.log("cpu_throttle", records)
        processor = CpuThrottleProcessor()
        with self.assertRaisesRegex(ValueError, "source read errors"):
            processor.process(log, params=Params())
        (data,) = processor.process(log, params=Params(allow_read_errors=True))
        self.assertEqual(int(data.frame.throttle_count.iloc[2]), large + 1)
        pd.testing.assert_extension_array_equal(
            data.frame.throttle_count_delta.array,
            pd.array([None, None, 1, 0, None, None, 2, 2], dtype="UInt64"),
        )
        self.assertEqual(len(data.charts), 2)
        core = data.charts[0].as_plotly(data.frame).data
        self.assertEqual(len(core), 2)
        self.assertEqual(len({trace.name for trace in core}), 2)
        self.assertTrue(all(trace.name.startswith("cpu0 [epoch ") for trace in core))
        self.assertEqual(len(data.charts[1].as_plotly(data.frame).data), 1)
        destination = Path(fixture.root) / "throttle.csv"
        data.to_csv(destination)
        pd.testing.assert_frame_equal(data.frame, Dataset.from_csv(destination).frame)
