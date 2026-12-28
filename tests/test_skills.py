"""Packaged skill resources, agent destinations, and installation behavior."""

import json
import runpy
import sys
from pathlib import Path

import pytest

from vsm.cli.main import main
from vsm.skill.installer import MANIFEST
from vsm.skill.resources import NAME, bundle


def test_project_installation_and_relative_venv(tmp_path, monkeypatch, capsys):
    project = tmp_path / "experiment with spaces"
    project.mkdir()
    monkeypatch.chdir(project)
    interpreter = project / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to(sys.executable)
    monkeypatch.setattr(sys, "executable", str(interpreter))

    assert main(["skill", "install", "opencode", "codex", "claude", "--project"]) == 0
    for root in (".opencode", ".agents", ".claude"):
        folder = project / root / "skills" / NAME
        assert (folder / "SKILL.md").read_bytes() == bundle()["SKILL.md"]
        environment = (folder / "environment.md").read_text()
        assert "Artifacts (automatic)" in environment and "vsm doctor --json" in environment
        assert json.loads((folder / MANIFEST).read_text())["python"] == ".venv/bin/python"
        assert (
            'relative to the project root): ".venv/bin/python"'
            in (folder / "environment.md").read_text()
        )
    assert "Possible duplicate installations:" in capsys.readouterr().out
    assert main(["skill", "install", "codex", "--project-dir", str(project)]) == 0
    assert "Up to date:" in capsys.readouterr().out


def test_global_adapter_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config = tmp_path / "opencode-config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    assert main(["skill", "install", "opencode", "codex", "claude"]) == 0
    for root in (config / "opencode", tmp_path / ".agents", tmp_path / ".claude"):
        assert root.joinpath("skills", NAME, "SKILL.md").is_file()


def test_custom_install_update_uninstall_preserve_local_content(tmp_path, capsys):
    root = tmp_path / "custom"
    skill = root / NAME
    args = ["--dest", str(root)]
    assert main(["skill", "install", *args, "--dry-run"]) == 0
    assert not root.exists()
    assert main(["skill", "install", *args]) == 0
    assert main(["skill", "doctor", *args]) == 0
    assert "Docs: OK" in capsys.readouterr().out
    managed = skill / "SKILL.md"
    local = skill / "notes.md"
    managed.write_text("customized", encoding="utf-8")
    local.write_text("my notes", encoding="utf-8")
    assert main(["skill", "status", *args]) == 1
    assert main(["skill", "update", *args]) == 1
    assert main(["skill", "uninstall", *args]) == 1
    assert managed.read_text() == "customized"
    assert main(["skill", "update", *args, "--force"]) == 0
    assert managed.read_bytes() == bundle()["SKILL.md"]
    assert main(["skill", "uninstall", *args]) == 0
    assert local.read_text() == "my notes"
    assert not managed.exists()
    assert not (skill / MANIFEST).exists()
    assert main(["skill", "install", *args, "--force"]) == 1
    assert local.is_file()


def test_update_missing_subdirectory_and_stale_binding(tmp_path, capsys):
    args = ["--dest", str(tmp_path)]
    assert main(["skill", "install", *args]) == 0
    folder = tmp_path / NAME
    reference = folder / "references"
    for path in reference.iterdir():
        path.unlink()
    reference.rmdir()
    missing = tmp_path / "missing-python"
    assert main(["skill", "update", *args, "--force"]) == 0
    manifest = folder / MANIFEST
    record = json.loads(manifest.read_text())
    record["python"] = str(missing)
    manifest.write_text(json.dumps(record))
    assert (reference / "runtime.md").is_file()
    assert main(["skill", "doctor", *args]) == 1
    assert str(missing) in capsys.readouterr().out


def test_symlink_at_managed_file_is_never_followed(tmp_path):
    args = ["--dest", str(tmp_path)]
    assert main(["skill", "install", *args]) == 0
    file = tmp_path / NAME / "SKILL.md"
    outside = tmp_path / "other.md"
    outside.write_text("original", encoding="utf-8")
    file.unlink()
    file.symlink_to(outside)
    assert main(["skill", "update", *args, "--force"]) == 1
    assert main(["skill", "uninstall", *args, "--force"]) == 1
    assert outside.read_text() == "original"


@pytest.mark.parametrize("filename", sorted(name for name in bundle() if name.endswith(".py")))
def test_recipe_loads_without_running_main(tmp_path, filename):
    source = bundle()[filename]
    path = tmp_path / Path(filename).name
    path.write_bytes(source)
    namespace = runpy.run_path(str(path))
    assert callable(namespace["main"]) and callable(namespace["cli"])
    assert sorted(tmp_path.iterdir()) == [path]


def test_untrusted_project_binding_is_inert(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["skill", "install", "codex", "--project"]) == 0
    manifest = tmp_path / ".agents" / "skills" / NAME / MANIFEST
    record = json.loads(manifest.read_text())
    record["python"] = "tools/script"
    manifest.write_text(json.dumps(record))
    original = manifest.read_bytes()

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected launch from a saved binding")

    monkeypatch.setattr("subprocess.run", forbidden)
    assert main(["skill", "doctor", "codex", "--project"]) == 1
    assert main(["skill", "update", "codex", "--project", "--force"]) == 1
    assert "--project-dir" in capsys.readouterr().err
    assert manifest.read_bytes() == original


@pytest.mark.parametrize("interrupt_after", ["backup", "publish"])
def test_interrupt_restores_files(tmp_path, monkeypatch, interrupt_after):
    args = ["--dest", str(tmp_path)]
    assert main(["skill", "install", *args]) == 0
    folder = tmp_path / NAME
    (folder / "SKILL.md").write_text("local edits")
    original = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    rename = Path.rename
    interrupted = False

    def interrupt(path, target):
        nonlocal interrupted
        result = rename(path, target)
        moves_old = path == folder / MANIFEST
        moves_new = target == folder / "SKILL.md"
        if not interrupted and (moves_old if interrupt_after == "backup" else moves_new):
            interrupted = True
            (folder / "notes.md").write_text("pending notes")
            raise KeyboardInterrupt
        return result

    monkeypatch.setattr(Path, "rename", interrupt)
    assert main(["skill", "update", *args, "--force"]) == 130
    assert interrupted
    assert all(path.read_bytes() == contents for path, contents in original.items())
    assert (folder / "notes.md").read_text() == "pending notes"


def test_artifact_binding_and_update(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("VSM_ARTIFACTS", raising=False)
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / "native bundle"
    directory.mkdir()
    args = ["codex", "--project"]
    binding = ["--artifacts", directory.name]
    assert main(["skill", "install", *args, *binding]) == 1
    (directory / "manifest.json").write_text('{"tools": {}}')
    assert main(["skill", "install", *args, *binding]) == 0
    skill = tmp_path / ".agents/skills" / NAME
    manifest = skill / MANIFEST
    assert json.loads(manifest.read_text())["artifacts"] == directory.name
    assert (
        'Artifacts (relative to the project root): "native bundle"'
        in (skill / "environment.md").read_text()
    )
    original = manifest.read_bytes()
    other = tmp_path / "new"
    other.mkdir()
    (other / "manifest.json").write_text('{"tools": {}}')
    monkeypatch.setenv("VSM_ARTIFACTS", str(other))
    assert main(["skill", "update", *args]) == 0
    assert manifest.read_bytes() == original
    (directory / "manifest.json").unlink()
    assert main(["skill", "doctor", *args]) == 0
    assert f"Artifacts: {other} (manifest.json present)" in capsys.readouterr().out
    monkeypatch.delenv("VSM_ARTIFACTS")
    assert main(["skill", "doctor", *args]) == 1
    assert f"Artifacts: {directory} (manifest.json missing)" in capsys.readouterr().out
    assert main(["skill", "update", *args, "--artifacts", str(other)]) == 0
    assert json.loads(manifest.read_text())["artifacts"] == "new"


def test_custom_artifact_binding_is_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "manifest.json").write_text("{}")
    args = ["--dest", str(tmp_path / "skills")]
    assert main(["skill", "install", *args, "--artifacts", "."]) == 0
    manifest = tmp_path / "skills" / NAME / MANIFEST
    record = json.loads(manifest.read_text())
    assert record["artifacts"] == str(tmp_path)
    record["artifacts"] = "../elsewhere"
    manifest.write_text(json.dumps(record))
    assert main(["skill", "status", *args]) == 1
