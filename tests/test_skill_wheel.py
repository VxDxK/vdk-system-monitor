"""Opt-in distribution smoke test using an already built wheel."""

import json
import os
import subprocess
import sys
import sysconfig
import venv
from pathlib import Path

import pytest
from test_binary import variant


@pytest.mark.skipif(
    not os.environ.get("VSM_TEST_WHEEL"), reason="set VSM_TEST_WHEEL to a built wheel"
)
def test_install_skill_from_wheel_outside_checkout(tmp_path):
    wheel = Path(os.environ["VSM_TEST_WHEEL"]).absolute()
    project = tmp_path / "experiments"
    project.mkdir()
    environment = tmp_path / "external venv"
    venv.EnvBuilder().create(environment)
    python = environment / "bin/python"
    env = os.environ | {"MPLCONFIGDIR": str(tmp_path / "matplotlib")}
    env.pop("VSM_ARTIFACTS", None)
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-deps",
            "--cache-dir",
            str(tmp_path / "uv-cache"),
            "--python",
            str(python),
            str(wheel),
        ],
        cwd=project,
        env=env,
        check=True,
        timeout=30,
    )
    site_packages = subprocess.check_output(
        [python, "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        cwd=project,
        text=True,
        timeout=10,
    ).strip()
    # Share the development venv's already installed runtime dependencies.
    # A path-only .pth does not execute the editable checkout's .pth files.
    assert Path(site_packages).is_relative_to(environment)
    (Path(site_packages) / "runtime-dependencies.pth").write_text(
        sysconfig.get_path("purelib") + "\n", encoding="utf-8"
    )
    installed = subprocess.check_output(
        [python, "-I", "-c", "import vsm; print(vsm.__file__)"],
        cwd=project,
        env=env,
        text=True,
        timeout=10,
    ).strip()
    assert Path(installed).is_relative_to(environment)

    def cli(*args: str, interpreter: Path = python) -> str:
        return subprocess.check_output(
            [interpreter, "-I", "-B", "-m", "vsm", *args],
            cwd=project,
            env=env,
            text=True,
            timeout=30,
        )

    cli("skill", "install", "opencode", "codex", "claude", "--project")
    for folder in (".opencode", ".agents", ".claude"):
        path = project / folder / "skills/vsm-scenarios"
        assert path.joinpath("SKILL.md").is_file()
        assert (path / "recipes/cpu_html.py").is_file()
        assert (path / "references/execution-environment.md").is_file()
        assert json.loads(path.joinpath(".vsm-install.json").read_text())["python"] == str(python)
    assert cli("skill", "doctor", "--project").count("Docs: OK") == 3
    assert (
        "asyncio.run" in json.loads(cli("docs", "recipes", "basic_monitoring", "--json"))["source"]
    )
    assert cli(
        "skill",
        "update",
        "codex",
        "--project",
        "--python",
        str(python),
        interpreter=Path(sys.executable),
    ).startswith("Up to date:")

    project_manifest = project / ".agents/skills/vsm-scenarios/.vsm-install.json"
    original = project_manifest.read_bytes()
    mismatch = subprocess.run(
        [sys.executable, "-I", "-m", "vsm", "skill", "update", "codex", "--project"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert mismatch.returncode == 1
    assert "--venv" in mismatch.stderr
    assert project_manifest.read_bytes() == original
    assert "Docs: OK" in cli(
        "skill",
        "doctor",
        "codex",
        "--project",
        "--venv",
        str(environment),
        interpreter=Path(sys.executable),
    )
    cli("skill", "update", "codex", "--project", "--python", sys.executable)
    assert json.loads(project_manifest.read_text())["python"] == sys.executable
    cli(
        "skill",
        "update",
        "codex",
        "--project",
        "--venv",
        str(environment),
        interpreter=Path(sys.executable),
    )
    assert project_manifest.read_bytes() == original

    bundle = project / "local bundle"
    bundle.mkdir()
    # Check discovery with non-executed ELF fixtures, independent of local builds.
    item = variant(bundle, architecture="x86_64")
    (bundle / "manifest.json").write_text(
        json.dumps({"tools": {"rfpoll": [item], "targetctl": [item]}})
    )
    cli(
        "skill",
        "update",
        "codex",
        "--project",
        "--venv",
        str(environment),
        "--artifacts",
        str(bundle),
        interpreter=Path(sys.executable),
    )
    assert json.loads(project_manifest.read_text())["artifacts"] == bundle.name
    probe = subprocess.run(
        [python, "-I", "-B", "-m", "vsm", "doctor", "--json"],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert probe.returncode == 1
    report = json.loads(probe.stdout)
    assert report["artifacts"]["directory"] is None
    assert "VSM_ARTIFACTS" in report["artifacts"]["message"]
    wakeup = report["asyncio_wakeup"]
    assert (Path(installed).parent / "cli/_wakeup.py").is_file()
    if wakeup["status"] == "error":
        # Some runners deny socketpair creation before the event loop can start.
        assert "PermissionError" in wakeup["message"]
    else:
        assert wakeup["status"] in {"ok", "delayed", "inconclusive"}
        assert len(wakeup["delays_ms"]) == 3
    configured = subprocess.run(
        [python, "-I", "-B", "-m", "vsm", "doctor", "--json"],
        cwd=project,
        env=env | {"VSM_ARTIFACTS": str(bundle)},
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    data = json.loads(configured.stdout)
    assert data["artifacts"]["directory"] == str(bundle)
    assert data["artifacts"]["status"] == "ok"
    assert configured.returncode == int(data["asyncio_wakeup"]["status"] != "ok")
    source = json.loads(cli("docs", "recipes", "cpu_html", "--json"))["source"]
    assert source == (project_manifest.parent / "recipes/cpu_html.py").read_text()
    assert "def cli()" in source and "async def main(" in source and "cpu.html" in source
