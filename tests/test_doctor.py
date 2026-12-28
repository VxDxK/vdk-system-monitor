"""Bounded controller diagnostics, including degraded worker wakeups."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_binary import variant

from vsm.cli import doctor
from vsm.cli.main import main


def build(directory):
    item = variant(directory, architecture="x86_64")
    manifest = {"tools": {"rfpoll": [item], "targetctl": [item]}}
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return manifest


@pytest.mark.parametrize(
    ("samples", "status"),
    [
        ([0.1, 0.2, 0.3], "ok"),
        ([301, 1, 302], "delayed"),
        ([300, 1, 2], "inconclusive"),
        ([1, 100, 120], "inconclusive"),
        ([1, 2], "error"),
        ([0, 0, -1], "error"),
        (None, "error"),
    ],
)
def test_wakeup_probe(monkeypatch, samples, status):
    def run(argv, *, timeout, **kwargs):
        assert argv[:3] == [sys.executable, "-I", "-B"]
        assert Path(argv[-1]).name == "_wakeup.py"
        assert 0 < timeout <= 5
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(samples))

    monkeypatch.setattr(subprocess, "run", run)
    assert doctor._wakeup()["status"] == status


def test_hung_and_failed_child(monkeypatch):
    def hang(argv, *, timeout, **kwargs):
        raise subprocess.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(subprocess, "run", hang)
    result = doctor._wakeup()
    assert result["status"] == "inconclusive" and "timed out" in result["message"]
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1, stderr="denied")
    )
    assert doctor._wakeup() == {"status": "error", "message": "denied"}


def test_local_checks_are_independent(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("VSM_ARTIFACTS", str(tmp_path / "absent"))
    monkeypatch.setattr(doctor, "_wakeup", lambda: {"status": "ok", "delays_ms": [1, 2, 3]})
    assert main(["doctor", "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["artifacts"]["directory"] == str(tmp_path / "absent")
    assert "manifest" in data["artifacts"]["message"]
    assert data["asyncio_wakeup"]["status"] == "ok"
    assert data["python"]["executable"] == sys.executable
    assert data["vsm"]["version"] and data["vsm"]["location"]
    build(tmp_path)
    assert main(["doctor", "--artifacts", str(tmp_path)]) == 0
    text = capsys.readouterr().out
    assert "targetctl" in text and "Asyncio wakeup: ok" in text
    monkeypatch.setenv("VSM_ARTIFACTS", str(tmp_path))
    monkeypatch.setattr(doctor, "_wakeup", lambda: {"status": "delayed"})
    assert main(["doctor", "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert not data["ok"] and data["artifacts"]["status"] == "ok"
    assert data["asyncio_wakeup"]["status"] == "delayed"


def test_invalid_or_incomplete_artifacts(tmp_path):
    path = tmp_path / "manifest.json"
    for invalid in ("[]", "bad", '{"tools": {}}', '{"tools": {"rfpoll": []}}'):
        path.write_text(invalid)
        assert doctor._artifacts(tmp_path)["status"] == "error"
    manifest = build(tmp_path)
    del manifest["tools"]["targetctl"]
    path.write_text(json.dumps(manifest))
    assert "targetctl" in doctor._artifacts(tmp_path)["message"]
    image = tmp_path / manifest["tools"]["rfpoll"][0]["file"]
    image.write_bytes(b"tampered")
    assert "hash mismatch" in doctor._artifacts(tmp_path)["message"]
