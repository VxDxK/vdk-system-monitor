"""Per-job fio window and capture contracts."""

import asyncio
import json
import shutil
import tempfile
import unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import pandas as pd
from support import FakeConnection, FakeProcess
from support import TestContext as ActionFixture

from vsm.action.fio import Fio
from vsm.clock import TargetClock
from vsm.connection.host import Host
from vsm.processing import Dataset, Params
from vsm.processor.fio import FioProcessor
from vsm.runtime import Run


class FioConnection(FakeConnection):
    names = ("n1", "n2", "n3", "n4", "n5")
    interrupted = False
    grouped = False

    async def sample_clock(self):
        return TargetClock(
            boot_id=self.target.boot_id, monotonic_ns=10**9, realtime_ns=10**10, uncertainty_ns=0
        )

    @asynccontextmanager
    async def launch(self, command, *, stdout, stderr):
        self.commands.append(command)
        flags = dict(arg.split("=", 1) for arg in command.argv if "=" in arg)
        prefix = flags["--write_bw_log"]
        bins = [0] * 1856
        bins[100], bins[128], bins[192] = 50, 45, 5
        jobs = []
        for number, name in enumerate(self.names, 1):
            jobs.append({"jobname": name, "groupid": 0, "read": {"io_bytes": 4096}})
            start = 1000 + number * 1000
            self.files[f"{prefix}_bw.{number}.log"] = (
                f"{start},1024,0,0,0\n{start},512,1,0,0\n{start},256,2,0,0\n"
                f"{start + 2000},2048,0,0,0\n"
            ).encode()
            self.files[f"{prefix}_iops.{number}.log"] = f"{start + 1},99,2,0,0\n".encode()
            self.files[f"{prefix}_clat_hist.{number}.log"] = (
                f"{start + 2},0,4096," + ",".join(map(str, bins)) + "\n"
            ).encode()
        count = len(jobs) if self.grouped else 1
        if self.grouped:
            jobs = jobs[:1]
        normal = "".join(
            f"{job['jobname']}: (groupid=0, jobs={count}): err= 0: pid=1\n" for job in jobs
        )
        stdout.path.write_text("Starting jobs\n" + json.dumps({"jobs": jobs}) + "\n" + normal)
        process = FakeProcess(None)
        if not self.interrupted:
            await process.stop()
        yield process


class FioTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.connection = FioConnection()
        self.ctx = ActionFixture(self.connection, directory.name)
        self.addAsyncCleanup(self.ctx.join)
        self.action = Fio(args=("jobs.fio",), interval=1000)

    async def test_five_jobs_and_csv(self):
        log = await self.action.run(self.ctx)
        self.assertTrue(log.complete)
        self.assertIn("--log_hist_msec=1000", self.connection.commands[-1].argv)
        summary, *jobs = FioProcessor().process(log, params=Params())
        self.assertEqual(len(summary.charts), 4)
        self.assertEqual(len(jobs), 5)
        for index, data in enumerate(jobs, 1):
            self.assertEqual(data.group_label, f"fio · n{index}")
            self.assertEqual(len(data.charts), 3)
            self.assertEqual(data.frame.time.min(), index)
        data = jobs[0]
        path = self.ctx.output_path("job.csv")
        data.to_csv(path)
        restored = Dataset.from_csv(path)
        self.assertEqual(restored.charts, data.charts)
        bw, iops, latency = [c.as_plotly(restored.frame) for c in restored.charts]
        self.assertEqual({trace.name for trace in bw.data}, {"read", "write", "trim"})
        self.assertEqual(bw.data[0].y[0], 1)
        self.assertTrue(pd.isna(bw.data[0].y[1]))
        self.assertEqual(iops.data[0].name, "trim")
        self.assertEqual(iops.data[0].y[0], 99)
        self.assertEqual([t.y[0] for t in latency.data], [0.0001, 0.000129, 0.000258])
        self.assertEqual([t.visible for t in latency.data], ["legendonly", "legendonly", None])
        self.assertEqual(len(data.charts[2].as_matplotlib(data.frame).axes[0].lines), 3)

    async def test_clones_and_missing_logs(self):
        self.connection.names = ("same", "same")
        log = await self.action.run(self.ctx)
        summary, first, second = FioProcessor().process(log, params=Params())
        self.assertNotEqual(first.group_label, second.group_label)
        self.assertEqual(summary.frame.job_label.nunique(), 2)
        self.ctx.output_path("fio_bw.1.log").unlink()
        with self.assertRaisesRegex(ValueError, "mismatch"):
            FioProcessor().process(log, params=Params())
        partial = replace(log, complete=False)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            FioProcessor().process(partial, params=Params())
        result = FioProcessor().process(partial, params=Params(allow_partial=True))
        self.assertIn("Missing partial", result[1].warnings[0])

    async def test_short_job_and_malformed_histogram(self):
        self.connection.names = ("short",)
        log = await self.action.run(self.ctx)
        for path in log.path.parent.glob("fio_*.log"):
            path.write_text("")
        _, job = FioProcessor().process(log, params=Params())
        self.assertTrue(job.frame.empty)
        self.assertEqual(len(job.warnings), 3)
        path = self.ctx.output_path("empty.csv")
        job.to_csv(path)
        self.assertEqual(Dataset.from_csv(path).charts, job.charts)
        self.ctx.output_path("fio_clat_hist.1.log").write_text("1000,0,4096,1,2,3")
        with self.assertRaisesRegex(ValueError, "1856"):
            FioProcessor().process(log, params=Params())

    async def test_grouped_windows_and_histogram_counts(self):
        self.connection.grouped = True
        action = Fio(args=("--group_reporting", "jobs.fio"), interval=1000)
        log = await action.run(self.ctx)
        self.assertIn("--output-format=json,normal", self.connection.commands[-1].argv)
        self.assertEqual(len(json.loads(log.path.read_text())["jobs"]), 1)
        self.assertTrue(self.ctx.output_path("fio_raw.log").exists())
        self.ctx.output_path("fio_bw.1.log").write_text(
            "1800,40,0,0,0\n2010,100,0,0,0\n2020,20,1,0,0\n6000,50,0,0,0\n"
        )
        self.ctx.output_path("fio_bw.2.log").write_text("2050,200,0,0,0\n")
        for member in range(1, 6):
            self.ctx.output_path(f"fio_iops.{member}.log").write_text("2000,11,2,0,0\n")
            bins = [0] * 1856
            bins[100 if member == 1 else 192] = 996 if member == 1 else 1
            self.ctx.output_path(f"fio_clat_hist.{member}.log").write_text(
                f"{2000 + member},0,4096," + ",".join(map(str, bins)) + "\n"
            )
        summary, data = FioProcessor().process(log, params=Params())
        self.assertEqual(summary.frame.member_count.tolist(), [5])
        self.assertEqual(data.group_label, "fio · Group 0 (5 jobs)")
        self.assertEqual(len(data.charts), 3)
        self.assertTrue(any("approximate" in warning for warning in data.warnings))
        first = data.frame[data.frame.time == 1]
        self.assertEqual(
            first.bandwidth_bytes_per_second.dropna().tolist(), [300 * 1024, 20 * 1024]
        )
        self.assertEqual(first.iops.dropna().tolist(), [55])
        self.assertEqual(first.p99_ms.dropna().tolist(), [0.0001])
        self.assertEqual(set(first.operation), {"read", "write", "trim"})
        path = self.ctx.output_path("group.csv")
        data.to_csv(path)
        restored = Dataset.from_csv(path)
        self.assertEqual(restored.charts, data.charts)
        self.assertEqual(len(restored.charts[2].as_matplotlib(restored.frame).axes[0].lines), 3)
        self.assertEqual(restored.charts[2].as_plotly(restored.frame).data[0].visible, "legendonly")

    async def test_inconsistent_group_membership_preserves_raw_files(self):
        self.connection.grouped = True
        with self.assertRaisesRegex(ValueError, "mismatch"):
            async with self.action.open(self.ctx) as capture:
                await capture.wait()
                path = self.ctx.output_path("fio_raw.log")
                path.write_text(path.read_text().replace("jobs=5", "jobs=4"))
        self.assertFalse(capture.log.complete)
        self.assertTrue(self.ctx.output_path("fio_bw.5.log").exists())
        self.assertTrue(path.exists())

    async def test_cancellation_pulls_logs(self):
        self.connection.interrupted = True
        started = asyncio.Event()

        async def collect():
            async with self.action.open(self.ctx) as capture:
                self.capture = capture
                started.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(collect())
        await started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(self.capture.log.complete)
        self.assertTrue(self.ctx.output_path("fio_bw.1.log").exists())

    def test_conflicts(self):
        for arg in (
            "--write_hist_log=x",
            "--per_job_logs=0",
            "--status-interval=1",
            "--log_avg_msec=42",
        ):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                Fio(args=(arg,), interval=1000)
            self.assertIsNone(Fio(args=(arg,)).interval)


class FioHostTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(shutil.which("fio"), "fio unavailable")
    async def test_host_job_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "jobs.fio"
            config.write_text(
                f"[global]\ndirectory={root}\nsize=1m\ntime_based=1\nruntime=1\nrate_iops=200\n"
                "[n1]\nrw=write\n[n2]\nstonewall\nrw=randrw\n"
            )
            async with asyncio.timeout(30), Run(root / "run") as run:
                host = await run.connect(Host())
                log = await host.do(Fio(args=(str(config),), interval=200))
            self.assertTrue(log.complete)
            _, first, second = FioProcessor().process(log, params=Params())
            self.assertEqual(set(first.frame.operation), {"write"})
            self.assertEqual(set(second.frame.operation), {"read", "write"})
            self.assertGreater(second.frame.time.min(), first.frame.time.min())
            self.assertTrue(second.frame.timestamp_ns.notna().all())

    @unittest.skipUnless(shutil.which("fio"), "fio unavailable")
    async def test_host_group_reporting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "groups.fio"
            config.write_text(
                "[global]\ngroup_reporting=1\nioengine=null\nsize=1m\ntime_based=1\nruntime=1\nrate_iops=200\n"
                "[n1]\nnumjobs=2\nrw=read\n[n2]\nrw=write\n[n3]\nnew_group\nrw=trim\n[n4]\nstonewall\nrw=randrw\n"
            )
            async with asyncio.timeout(30), Run(root / "run") as run:
                host = await run.connect(Host())
                log = await host.do(Fio(args=(str(config),), interval=200))
            summary, first, second, third = FioProcessor().process(log, params=Params())
            self.assertEqual(
                summary.frame.drop_duplicates("group_id").member_count.tolist(), [3, 1, 1]
            )
            self.assertEqual(set(first.frame.operation), {"read", "write"})
            self.assertEqual(set(second.frame.operation), {"trim"})
            self.assertEqual(set(third.frame.operation), {"read", "write"})
            self.assertGreater(third.frame.time.min(), first.frame.time.min())
