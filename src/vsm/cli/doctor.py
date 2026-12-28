"""Local controller diagnostics without connecting to a target or launching native tools."""

import argparse
import json
import math
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import vsm


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("doctor", help="Check controller, artifacts and asyncio wakeups.")
    parser.add_argument("--json", action="store_true", help="Print structured diagnostics.")
    parser.add_argument("--artifacts", type=Path, help="Override the controller bundle directory.")
    parser.set_defaults(handler=run)


def _wakeup() -> dict:
    try:
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("_wakeup.py"))],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        if child.returncode:
            return {
                "status": "error",
                "message": child.stderr.strip() or f"exit {child.returncode}",
            }
        samples = json.loads(child.stdout)
        if (
            not isinstance(samples, list)
            or len(samples) != 3
            or not all(type(x) in (float, int) and math.isfinite(x) and x >= 0 for x in samples)
        ):
            raise ValueError("invalid wakeup samples")
    except subprocess.TimeoutExpired:
        return {"status": "inconclusive", "message": "Wakeup probe timed out after 4 seconds."}
    except (ValueError, OSError) as error:
        return {"status": "error", "message": str(error)}
    result = {"status": "ok", "delays_ms": samples}
    if sorted(samples)[1] >= 200:
        result.update(
            status="delayed",
            message="Repeated slow callbacks. Check execution restrictions and load before running a scenario.",
        )
    elif max(samples) >= 100:
        result.update(status="inconclusive", message="Variable callback delay. Repeat the check.")
    return result


def _artifacts(directory: Path | None) -> dict:
    from vsm.binary import artifact_directory, inspect_bundle
    from vsm.models import CapabilityUnavailable

    result = {"status": "error", "directory": None}
    try:
        path = artifact_directory(directory).absolute()
        result["directory"] = str(path)
        tools = inspect_bundle(path)
    except (CapabilityUnavailable, OSError, RuntimeError) as error:
        result["message"] = str(error)
        return result
    result["tools"] = tools
    missing = sorted({"targetctl", "rfpoll"} - tools.keys())
    if missing:
        result["message"] = "Missing tools for Host CPU monitoring: " + ", ".join(missing)
    else:
        result["status"] = "ok"
    return result


def run(options: argparse.Namespace) -> int:
    artifacts = _artifacts(options.artifacts)
    wakeup = _wakeup()
    ok = artifacts["status"] == wakeup["status"] == "ok"
    report = {
        "ok": ok,
        "python": {"executable": sys.executable, "version": platform.python_version()},
        "vsm": {"location": vsm.__file__, "version": version("vsm")},
        "artifacts": artifacts,
        "asyncio_wakeup": wakeup,
    }
    if options.json:
        print(json.dumps(report))
    else:
        print(f"Python {platform.python_version()} at {sys.executable}")
        print(f"vsm {report['vsm']['version']} at {vsm.__file__}")
        print(f"Artifacts: {artifacts['status']} ({artifacts['directory'] or 'unconfigured'})")
        for name, targets in artifacts.get("tools", {}).items():
            print(f"  {name}: {', '.join(targets)}")
        print(f"Asyncio wakeup: {wakeup['status']}")
        if "delays_ms" in wakeup:
            print(f"  Callback delays (ms): {wakeup['delays_ms']}")
        for check in (artifacts, wakeup):
            if "message" in check:
                print(check["message"])
    return int(not ok)
