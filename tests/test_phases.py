import asyncio
import tempfile
import unittest
from datetime import timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from vsm.chart.phase_timeline import PhaseTimeline
from vsm.models import OwnershipError
from vsm.output.charts import Backend, ExportOptions, export_charts
from vsm.output.phases import phase_dataset
from vsm.processing import Dataset
from vsm.runtime import PhaseInterval, Run


class RunPhaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_transitions_restore_previous_phases_at_the_same_boundary(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch("vsm.runtime.monotonic_ns", side_effect=[10, 20, 30, 40, 50, 60, 70, 80]),
            patch("vsm.runtime.time_ns", return_value=1000),
        ):
            run = Run(Path(root) / "run")
            with self.assertRaises(OwnershipError):
                run.set_phase("A")
            async with run:
                run.set_phase("A")
                run.set_phase("A")
                run.set_phase("B")
                snapshot = run.phase_intervals
                run.set_phase("C")
                run.restore_phase()
                run.restore_phase()
                run.restore_phase()
                with self.assertRaises(ValueError):
                    run.restore_phase()
                run.set_phase("D")
                run.clear_phase()
                run.clear_phase()
                with self.assertRaises(ValueError):
                    run.restore_phase()
            self.assertEqual(len(snapshot), 1)
            self.assertEqual(
                [(p.name, p.start_utc_ns, p.end_utc_ns) for p in run.phase_intervals],
                [
                    ("A", 1000, 1010),
                    ("B", 1010, 1020),
                    ("C", 1020, 1030),
                    ("B", 1030, 1040),
                    ("A", 1040, 1050),
                    ("D", 1060, 1070),
                ],
            )

    async def test_active_phase_closes_on_run_exit(self):
        async def start(run: Run, error: BaseException | None) -> None:
            async with run:
                run.set_phase("Work")
                if error is not None:
                    raise error

        for error in (None, RuntimeError("work failed"), asyncio.CancelledError()):
            with (
                self.subTest(error=error),
                tempfile.TemporaryDirectory() as root,
                patch("vsm.runtime.monotonic_ns", side_effect=[10, 30]),
                patch("vsm.runtime.time_ns", return_value=1000),
            ):
                run = Run(Path(root) / "run")

                if error is None:
                    await start(run, error)
                else:
                    expected = (
                        asyncio.CancelledError
                        if isinstance(error, asyncio.CancelledError)
                        else ExceptionGroup
                    )
                    with self.assertRaises(expected):
                        await start(run, error)
                self.assertEqual(
                    run.phase_intervals,
                    (PhaseInterval(name="Work", start_utc_ns=1000, end_utc_ns=1020),),
                )


class PhaseTimelineTests(unittest.TestCase):
    def test_roundtrip_gap_color_duration_timezone_and_static_export(self):
        data = phase_dataset(
            PhaseInterval(name=name, start_utc_ns=start * 10**9, end_utc_ns=end * 10**9)
            for name, start, end in (("A", 1, 3), ("B", 4, 5), ("A", 5, 6))
        )
        zone = timezone(timedelta(hours=3))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "phases.csv"
            data.to_csv(path)
            restored = Dataset.from_csv(path)
            pd.testing.assert_frame_equal(data.frame, restored.frame)
            (chart,) = restored.charts
            self.assertIsInstance(chart, PhaseTimeline)
            plot = chart.as_plotly(restored.frame, timezone=zone)
            (bar,) = plot.data
            self.assertEqual(bar.orientation, "h")
            self.assertEqual(tuple(bar.x), (2000, 1000, 1000))
            self.assertEqual(
                tuple(bar.base),
                ("1970-01-01T03:00:01", "1970-01-01T03:00:04", "1970-01-01T03:00:05"),
            )
            self.assertEqual(bar.marker.color[0], bar.marker.color[2])
            self.assertNotEqual(bar.marker.color[0], bar.marker.color[1])
            self.assertEqual(bar.customdata[0][1], "1970-01-01T03:00:03+03:00")
            self.assertIn("UTC+03:00", plot.layout.xaxis.title.text)
            (report,) = export_charts(
                (restored,),
                Path(root) / "static.html",
                options=ExportOptions(backend=Backend.MATPLOTLIB, timezone=zone),
            )
            self.assertIn("data:image/png;base64,", report.read_text())
