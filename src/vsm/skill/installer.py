"""Install wheel resources while preserving locally owned files."""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import stat
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path, PurePosixPath
from tempfile import mkdtemp

from vsm.skill.resources import NAME, bundle

MANIFEST = ".vsm-install.json"
ENVIRONMENT = "environment.md"


@dataclass(frozen=True)
class Installation:
    version: str
    python: str
    files: dict[str, str]
    artifacts: str | None = None

    def interpreter(self, destination: Path) -> Path:
        return self._resolve(destination, self.python)

    def artifact_path(self, destination: Path) -> Path | None:
        return self._resolve(destination, self.artifacts) if self.artifacts else None

    @staticmethod
    def _resolve(destination: Path, binding: str) -> Path:
        path = Path(binding)
        if path.is_absolute():
            return path
        if len(destination.parents) < 3 or destination.parent.parent.name not in (
            ".claude",
            ".opencode",
            ".agents",
        ):
            raise ValueError(f"{destination}: relative binding requires a project")
        return destination.parents[2] / path


def digests(files: dict[str, bytes]) -> dict[str, str]:
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


def _safe_name(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        not path.is_absolute()
        and str(path) == name
        and bool(path.parts)
        and all(part != ".." for part in path.parts)
        and name != MANIFEST
    )


def _read_manifest(destination: Path) -> Installation:
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError(f"{destination}: expected a skill directory")
    path = _file(destination, MANIFEST)
    if not path.is_file():
        raise ValueError(f"{destination}: skill is not managed by vsm")
    try:
        record = Installation(**json.loads(path.read_text(encoding="utf-8")))
        bindings = [record.python]
        if record.artifacts is not None:
            bindings.append(record.artifacts)
        for binding in bindings:
            if (
                not isinstance(binding, str)
                or not binding
                or "\0" in binding
                or ".." in Path(binding).parts
            ):
                raise ValueError
        if (
            not isinstance(record.version, str)
            or not isinstance(record.files, dict)
            or not all(
                _safe_name(name) and isinstance(digest, str)
                for name, digest in record.files.items()
            )
            or not {"SKILL.md", ENVIRONMENT} <= record.files.keys()
        ):
            raise ValueError
        return record
    except (ValueError, TypeError) as error:
        raise ValueError(f"{path}: invalid installation manifest") from error


def _file(destination: Path, name: str) -> Path:
    path = destination
    parts = PurePosixPath(name).parts
    for part in parts[:-1]:
        path /= part
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError(f"{path}: expected a regular directory")
    path /= parts[-1]
    if path.is_symlink() or (path.exists() and not stat.S_ISREG(path.stat().st_mode)):
        raise ValueError(f"{path}: expected a regular file")
    return path


def inspect_installation(destination: Path) -> tuple[Installation | None, list[str]]:
    if not destination.exists() and not destination.is_symlink():
        return None, []
    record = _read_manifest(destination)
    changed = []
    for name, digest in record.files.items():
        path = _file(destination, name)
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            changed.append(name)
    return record, changed


def _payload(
    python: Path, project: Path | None, artifacts: Path | None
) -> tuple[Installation, dict[str, bytes]]:
    def bind(path: Path) -> Path:
        return path.relative_to(project) if project and path.is_relative_to(project) else path

    def describe(path: Path) -> str:
        location = "absolute path" if path.is_absolute() else "relative to the project root"
        return f"({location}): {json.dumps(str(path), ensure_ascii=False)}"

    interpreter = bind(python)
    directory = bind(artifacts) if artifacts else None
    artifact_hint = (
        f"Artifacts {describe(directory)}"
        if directory
        else "Artifacts (automatic): use VSM_ARTIFACTS or the imported vsm checkout's `artifacts/` "
        "from any working directory. Run `vsm doctor --json` before requesting a path."
    )
    installed_version = version("vsm")
    files = bundle()
    files[ENVIRONMENT] = (
        "# VSM Python environment\n\n"
        f"Scope: {'project' if project else 'user or custom'}\n\n"
        f"Interpreter {describe(interpreter)}\n\n"
        f"{artifact_hint}\n\n"
        f"Package version at installation: {installed_version}\n"
    ).encode()
    return Installation(
        installed_version, str(interpreter), digests(files), str(directory) if directory else None
    ), files


@contextmanager
def _directory_lock(directory: Path):
    # The controller is Linux. Lock the directory itself so there is no lock file to manage.
    import fcntl

    directory.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _replace(destination: Path, previous: Installation | None, files: dict[str, bytes]) -> None:
    directory = Path(mkdtemp(prefix=".vsm-skill-", dir=destination.parent))
    stage = directory / "new"
    backup = directory / "old"
    # Only move managed files. User files stay in place, even during concurrent edits.
    keep_backup = False
    try:
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if previous is None:
            stage.rename(destination)
            return
        old = [*previous.files, MANIFEST]
        attempted = []
        try:
            for name in old:
                original = _file(destination, name)
                if original.exists():
                    saved = backup / name
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    original.rename(saved)
            for name in files:
                target = _file(destination, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                attempted.append(name)
                (stage / name).rename(target)
        except BaseException:
            # Even an interrupt just after rename must leave the previous copy recoverable.
            keep_backup = True
            try:
                for name in reversed(attempted):
                    if not (stage / name).exists():
                        (destination / name).unlink(missing_ok=True)
                for name in old:
                    saved = backup / name
                    if saved.exists():
                        saved.rename(destination / name)
            except BaseException as error:
                raise OSError(f"{destination}: recovery files retained at {directory}") from error
            keep_backup = False
            raise
        for parent in sorted({(destination / name).parent for name in old}, reverse=True):
            with suppress(OSError):
                parent.rmdir()
    finally:
        if not keep_backup:
            shutil.rmtree(directory)


def change(
    destination: Path,
    operation: str,
    *,
    python: Path,
    project: Path | None,
    force: bool,
    dry_run: bool,
    rebind: bool = False,
    artifacts: Path | None = None,
) -> str:
    if operation != "install" and not destination.parent.is_dir():
        raise ValueError(f"{destination}: {NAME} is not installed")
    lock = nullcontext() if dry_run else _directory_lock(destination.parent)
    with lock:
        previous, changed = inspect_installation(destination)
        if previous is None and operation in ("update", "uninstall"):
            raise ValueError(f"{destination}: {NAME} is not installed")
        if previous and operation != "uninstall" and not rebind:
            bound = previous.interpreter(destination)
            if bound != python:
                command = [str(bound), "-m", "vsm", "skill", "update"]
                if project is None:
                    command.extend(["--dest", str(destination.parent)])
                else:
                    from vsm.skill.agents import AGENTS

                    agent = next(
                        name
                        for name, adapter in AGENTS.items()
                        if adapter.roots(project)[1] == destination.parent
                    )
                    command.extend([agent, "--project-dir", str(project)])
                raise ValueError(
                    f"{destination}: Python binding differs. After verifying the path, run "
                    f"{shlex.join(command)} or explicitly rebind with --python or --venv"
                )
        if changed and not force:
            raise ValueError(
                f"{destination}: modified or missing files: {', '.join(changed)}; use --force to replace them"
            )

        files = {}
        if operation != "uninstall":
            if artifacts is not None and not (artifacts / "manifest.json").is_file():
                raise ValueError(
                    f"{artifacts}: --artifacts requires a directory containing manifest.json"
                )
            if artifacts is None and previous:
                artifacts = previous.artifact_path(destination)
            record, files = _payload(python, project, artifacts)
            if previous == record and not changed:
                return f"Up to date: {destination}"
            for name in files:
                path = _file(destination, name)
                if path.exists() and (previous is None or name not in previous.files):
                    raise ValueError(f"{path}: file is not managed by vsm")
            files[MANIFEST] = (json.dumps(asdict(record), indent=2) + "\n").encode()
        if dry_run:
            return f"Would {operation}: {destination}"
        _replace(destination, previous, files)
    return f"{operation.capitalize()} complete: {destination}"
