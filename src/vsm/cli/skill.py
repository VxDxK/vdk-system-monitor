"""Manage the bundled scenario-authoring Skill."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from vsm.skill.agents import AGENTS, discovery_roots
from vsm.skill.resources import NAME


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("skill", help="Manage the vsm scenario-authoring Skill.")
    operations = parser.add_subparsers(dest="operation", required=True)
    operations.add_parser("list").set_defaults(handler=list_agents)
    for operation in ("install", "update", "uninstall", "status", "doctor"):
        sub = operations.add_parser(operation)
        sub.add_argument("agents", nargs="*", metavar="AGENT")
        location = sub.add_mutually_exclusive_group()
        location.add_argument("--project", action="store_true", help="Use the current directory.")
        location.add_argument("--project-dir", type=Path, help="Use the given project directory.")
        location.add_argument("--dest", type=Path, help="Use an arbitrary skills directory.")
        if operation in ("install", "update", "doctor"):
            binding = sub.add_mutually_exclusive_group()
            binding.add_argument(
                "--python", type=Path, help="Use the specified Python interpreter."
            )
            binding.add_argument(
                "--venv", type=Path, help="Use Python from this virtual environment."
            )
        if operation in ("install", "update"):
            sub.add_argument("--artifacts", type=Path, help="Bind a controller bundle directory.")
        if operation in ("install", "update", "uninstall"):
            sub.add_argument("--dry-run", action="store_true", help="Show changes without writing.")
            sub.add_argument(
                "--force", action="store_true", help="Replace or remove modified managed files."
            )
        sub.set_defaults(handler=run, command_parser=sub)


def list_agents(_options: argparse.Namespace) -> int:
    print(NAME)
    for name, agent in AGENTS.items():
        user, project = agent.roots(Path.cwd())
        print(f"  {name}: {user} or {project.relative_to(Path.cwd())}")
    print("  Other agents: --dest PATH")
    return 0


def _absolute(path: Path) -> Path:
    # Preserve the venv entry point even when it is a symlink.
    return Path(os.path.abspath(path.expanduser()))


def _other_python(options: argparse.Namespace) -> int | None:
    python = options.python or (options.venv / "bin/python" if options.venv else None)
    if python is None:
        return None
    python = _absolute(python)
    if python == _absolute(Path(sys.executable)):
        return None
    # A launcher may delegate to a different sys.executable. Bind that Python once.
    args = [
        str(python),
        "-I",
        "-B",
        "-c",
        (
            "import sys; from vsm.cli.main import main; "
            "sys.exit(main([*sys.argv[1:], '--python', sys.executable]))"
        ),
        "skill",
        options.operation,
        *options.agents,
    ]
    for flag in ("project", "force", "dry_run"):
        if getattr(options, flag, False):
            args.append("--" + flag.replace("_", "-"))
    for flag in ("project_dir", "dest", "artifacts"):
        if path := getattr(options, flag, None):
            args.extend(["--" + flag.replace("_", "-"), str(path)])
    return subprocess.run(args, check=False).returncode


def _probe(python: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            [python, "-I", "-B", *args], capture_output=True, text=True, timeout=15, check=False
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{python}: documentation check timed out") from error
    if result.returncode:
        raise ValueError(f"{python}: {result.stderr.strip() or f'exit {result.returncode}'}")
    return result.stdout.strip()


def _check_artifacts(bound: Path | None) -> bool:
    from vsm.binary import artifact_directory
    from vsm.models import CapabilityUnavailable

    try:
        # The agent supplies the binding only when the environment has no override.
        directory = artifact_directory(None if os.environ.get("VSM_ARTIFACTS") else bound)
    except CapabilityUnavailable:
        print("  Artifacts: unconfigured (optional for authoring)")
        return True
    present = (directory / "manifest.json").is_file()
    print(
        f"  Artifacts: {directory.absolute()} (manifest.json {'present' if present else 'missing'})"
    )
    return present or not (bound or os.environ.get("VSM_ARTIFACTS"))


def _status(destination: Path, *, doctor: bool) -> int:
    from vsm.skill.installer import ENVIRONMENT, inspect_installation

    print(destination)
    try:
        record, changed = inspect_installation(destination)
        if record is None:
            print("  Not installed")
            return 0
        python = record.interpreter(destination)
        print(f"  Python: {python}\n  Installed from: vsm {record.version}")
        print(f"  Files: {'modified or missing: ' + ', '.join(changed) if changed else 'OK'}")
        bound = record.artifact_path(destination)
        if bound is not None:
            print(f"  Bound artifacts: {bound}")
        if doctor:
            trusted = _absolute(Path(sys.executable))
            if python != trusted:
                print("  Different Python binding. Check it explicitly with --python or --venv.")
                return 1
            python = trusted
            package = _probe(python, "-m", "vsm", "--version")
            _probe(python, "-m", "vsm", "docs", "actions", "--brief")
            hashes = json.loads(
                _probe(
                    python,
                    "-c",
                    "import json; from vsm.skill.installer import bundle, digests; "
                    "print(json.dumps(digests(bundle())))",
                )
            )
            current = package == f"vsm {record.version}" and hashes == {
                name: digest for name, digest in record.files.items() if name != ENVIRONMENT
            }
            print(f"  Bound package: {package}\n  Docs: OK")
            print(f"  Bundle: {'up to date' if current else 'update available from bound package'}")
            available = _check_artifacts(bound)
            return int(bool(changed) or not current or not available)
        return int(bool(changed))
    except (ValueError, OSError) as error:
        print(f"  {error}")
        return 1


def run(options: argparse.Namespace) -> int:
    from vsm.skill.installer import change

    op = options.operation
    read_only = op in ("doctor", "status")
    if set(options.agents) - AGENTS.keys():
        options.command_parser.error("AGENT must be opencode, codex, or claude")
    if options.dest and options.agents:
        options.command_parser.error("--dest cannot be combined with AGENT")
    if not (options.agents or options.dest or read_only):
        options.command_parser.error("specify at least one AGENT or --dest")
    if op in ("install", "update", "doctor"):
        result = _other_python(options)
        if result is not None:
            return result
    project_only = options.project or options.project_dir is not None
    project = _absolute(options.project_dir or Path.cwd())
    destinations = {}
    if options.dest:
        destinations[_absolute(options.dest) / NAME] = ()
    else:
        for name in dict.fromkeys(options.agents or AGENTS):
            user, local = AGENTS[name].roots(project)
            roots = (local,) if project_only else ((user, local) if read_only else (user,))
            for root in roots:
                path = root / NAME
                destinations[path] = (*destinations.get(path, ()), name)
    status = 0
    for destination in destinations:
        if read_only:
            status |= _status(destination, doctor=op == "doctor")
        else:
            try:
                print(
                    change(
                        destination,
                        op,
                        python=_absolute(Path(sys.executable)),
                        project=project if project_only else None,
                        force=options.force,
                        dry_run=options.dry_run,
                        artifacts=_absolute(options.artifacts)
                        if getattr(options, "artifacts", None)
                        else None,
                        rebind=bool(
                            getattr(options, "python", None) or getattr(options, "venv", None)
                        ),
                    )
                )
            except (ValueError, OSError) as error:
                print(f"vsm: {error}", file=sys.stderr)
                status = 1
    for destination, agents in destinations.items():
        if op != "uninstall" and destination.is_dir():
            others = {
                root / NAME
                for name in agents
                for root in discovery_roots(name, project)
                if (root / NAME / "SKILL.md").is_file()
            } - {destination}
            if others:
                print("  Possible duplicate installations: " + ", ".join(map(str, sorted(others))))
    return status
