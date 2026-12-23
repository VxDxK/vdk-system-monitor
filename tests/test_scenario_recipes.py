"""Execute every packaged recipe with real Run scopes and controlled devices."""

import asyncio
import inspect
import os
import runpy
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from vsm.action.capture import Capture
from vsm.action.cpu_freq import CpuFreq
from vsm.action.iperf import Iperf
from vsm.action.launch import Launch
from vsm.action.registry import ACTION_TYPES
from vsm.action.scan_processes import ScanProcesses
from vsm.action.stress_ng import StressNg
from vsm.cli._relations import ACTION_PROCESSORS
from vsm.models import CollectionSourcesUnavailable, DeviceId, ProcessIdentity, ProcessSet
from vsm.processing import Dataset, Params
from vsm.processor.registry import PROCESSORS
from vsm.runtime import Run
from vsm.skill.resources import recipes

RECIPES = dict(recipes())


def sample() -> Dataset:
    return Dataset(frame=pd.DataFrame({"value": [1]}), group_label="Test", data_label="sample")


def selection(*pids):
    return ProcessSet(
        ProcessIdentity(
            device_id=DeviceId("host"), pid=pid, start_ticks=1, boot_id="boot", name="target"
        )
        for pid in pids
    )


class DeviceDouble:
    def __init__(self):
        self.open = []
        self.bundle_dirs = []
        self.commands = []
        self.waited = False
        self.matches = selection(os.getpid(), os.getpid() + 1)

    async def processes(self):
        return self.matches[1:]

    async def wait(self):
        assert isinstance(self.open[0], Launch)
        assert len(self.open) == 2
        self.waited = True

    @asynccontextmanager
    async def use(self, action):
        assert hasattr(action, "open")
        if isinstance(action, CpuFreq):
            raise CollectionSourcesUnavailable("no frequency source")
        if hasattr(action, "processes"):
            assert action.processes == self.matches[1:]
        self.open.append(action)
        capture = Capture()
        try:
            yield self if isinstance(action, Launch) else capture
        finally:
            assert self.open.pop() is action
            capture.finalize(action)

    async def do(self, action):
        assert hasattr(action, "run")
        if isinstance(action, ScanProcesses):
            return self.matches
        assert self.open
        if isinstance(action, Iperf):
            assert self.open[0].server and not action.server
            assert action.port == self.open[0].port
        else:
            assert isinstance(action, (Launch, StressNg))
        self.commands.append(action)
        await asyncio.sleep(0)
        return action


def load_recipe(name, monkeypatch, device):
    path = Path(__file__).parents[1] / "src/vsm/skills/vsm-scenarios/recipes" / f"{name}.py"
    namespace = runpy.run_path(str(path))["main"].__globals__
    reports = []

    async def connect(run, backend, *, label=None):
        assert run.active
        device.bundle_dirs.append(run.binaries.directory)
        assert hasattr(backend, "connect")
        return device

    async def pause(seconds):
        assert device.open and seconds > 0
        await asyncio.sleep(0)

    async def process(processor, source, *, params):
        assert not device.open
        assert isinstance(params, Params)
        action_name = next(key for key, cls in ACTION_TYPES.items() if cls is type(source))
        assert any(
            type(processor) is type(PROCESSORS[key]) for key in ACTION_PROCESSORS[action_name]
        )
        return [sample()]

    def export(datasets, path, **kwargs):
        assert all(isinstance(item, Dataset) for item in datasets)
        assert path.parent.is_dir() and path.suffix == ".html"
        assert not device.open
        reports.append((datasets, kwargs, path))

    monkeypatch.setattr(Run, "connect", connect)
    namespace.update(
        asyncio=SimpleNamespace(sleep=pause, TaskGroup=asyncio.TaskGroup, run=asyncio.run),
        process=process,
        export_charts=export,
    )
    return namespace["main"], reports


@pytest.mark.parametrize("name", sorted(RECIPES))
async def test_recipe_lifecycle(name, tmp_path, monkeypatch, capsys):
    device = DeviceDouble()
    main, reports = load_recipe(name, monkeypatch, device)
    source = tmp_path / "input.csv"
    sample().to_csv(source)
    output = tmp_path / "new"
    args = {
        "output": output,
        "binaries": None,
        "seconds": 2,
        "duration": 2,
        "destination": "example.test",
        "username": "user",
        "ssh_host": None,
        "command": ("sleep", "2"),
        "first": ("sleep", "1"),
        "second": ("sleep", "2"),
        "thermal": True,
        "frequency": True,
        "repetitions": 3,
        "columns": 3,
        "static": True,
        "port": 5201,
        "address": "192.0.2.1",
        "pattern": "target",
        "csv_paths": [source],
        "report": tmp_path / "report.html",
    }
    result = main(**{key: args[key] for key in inspect.signature(main).parameters})
    if inspect.isawaitable(result):
        result = await result
    assert len(reports) == 1
    datasets, options, report = reports[0]
    assert result == report
    assert datasets and not device.open
    if name in ("cpu_throttling", "dynamic_collectors"):
        assert "no frequency source" in capsys.readouterr().err
    if name in ("cpu_throttling", "custom_report", "phased_experiment"):
        assert len(datasets[0].frame) == 3
    if name == "cpu_html":
        streams = capsys.readouterr()
        assert result == output / "cpu.html"
        assert not streams.out
        assert "Sampling CPU for 2 seconds" in streams.err
        assert not list(output.rglob("*.csv*"))
        assert "loop_factory" not in RECIPES[name]
    if name == "workload_monitoring":
        assert device.waited
    if name == "parallel_workloads":
        assert len(device.commands) == 2
    if name == "repeated_experiment":
        assert len(list(output.glob("trial-*/cpu-0.csv.json"))) == len(device.commands) == 3
    if name == "custom_report":
        assert options["options"].columns == 3
    if name == "dynamic_collectors":
        assert len(datasets) == 2


async def test_controller_only_is_no_match(tmp_path, monkeypatch):
    device = DeviceDouble()
    device.matches = selection(os.getpid())
    main, _ = load_recipe("process_monitoring", monkeypatch, device)
    with pytest.raises(ValueError, match="non-empty"):
        await main(tmp_path / "unused", seconds=1, pattern=" ")
    with pytest.raises(ExceptionGroup) as failure:
        await main(tmp_path / "run", seconds=1, pattern="absent")
    assert "No target processes matched" in str(failure.value.exceptions[0])
    assert not device.open


CLI_OPTIONS = {
    "cpu_throttling": ["--duration", "2"],
    "custom_report": ["--command", "sleep", "2"],
    "multi_device": ["--destination", "example.test"],
    "network_benchmark": ["--destination", "example.test", "--address", "192.0.2.1"],
    "parallel_workloads": ["--first", "sleep 1", "--second", "sleep 2"],
    "phased_experiment": ["--command", "sleep", "2"],
    "process_monitoring": ["--pattern", "target"],
    "repeated_experiment": ["--command", "sleep", "2"],
    "ssh_monitoring": ["--destination", "example.test"],
    "workload_monitoring": ["--command", "sleep", "2"],
}


@pytest.mark.parametrize("name", sorted(RECIPES.keys() - {"offline_analysis"}))
def test_live_recipe_cli(name, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    device = DeviceDouble()
    main, reports = load_recipe(name, monkeypatch, device)
    assert inspect.iscoroutinefunction(main)
    cli = main.__globals__["cli"]
    options = CLI_OPTIONS.get(name, [])
    monkeypatch.setattr(sys, "argv", [name, *options])
    before = datetime.now()
    cli()
    after = datetime.now()
    path = reports[0][2]
    assert capsys.readouterr().out.strip() == str(path.resolve())
    assert path.parent.parent == Path("runs")
    stamp, scenario = path.parent.name.rsplit("_", 1)
    assert scenario == name.replace("_", "-")
    assert before <= datetime.strptime(stamp, "%Y-%m-%d_%H-%M-%S_%f") <= after
    assert device.bundle_dirs and all(directory is None for directory in device.bundle_dirs)

    device.bundle_dirs.clear()
    override = tmp_path / "explicit output"
    bundle = tmp_path / "native bundle"
    monkeypatch.setattr(
        sys, "argv", [name, "--output", str(override), "--artifacts", str(bundle), *options]
    )
    cli()
    assert reports[1][2].parent == override
    assert capsys.readouterr().out.strip() == str(reports[1][2])
    assert device.bundle_dirs and all(directory == bundle for directory in device.bundle_dirs)
    with pytest.raises(FileExistsError):
        cli()
    assert len(reports) == 2


def test_local_time_and_sort_order(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["cpu_html.py"])
    main, reports = load_recipe("cpu_html", monkeypatch, DeviceDouble())
    # Freeze two UTC instants that straddle midnight in the controller's local zone.
    instants = iter(
        [
            datetime.fromisoformat("2026-12-31T19:59:59.123456Z"),
            datetime.fromisoformat("2026-12-31T20:00:00.234567Z"),
        ]
    )

    class LocalTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(next(instants).timestamp(), tz)

    main.__globals__["datetime"] = LocalTime
    try:
        with monkeypatch.context() as environment:
            environment.setenv("TZ", "UTC-4")
            time.tzset()
            for _ in range(2):
                main.__globals__["cli"]()
    finally:
        time.tzset()
    names = [path.parent.name for _, _, path in reports]
    assert names == ["2026-12-31_23-59-59_123456_cpu-html", "2027-01-01_00-00-00_234567_cpu-html"]
    assert names == sorted(names)
