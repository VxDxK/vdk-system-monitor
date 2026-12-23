"""Contract for fio's per-thread interval logs."""

import re
from pathlib import Path

LOG_NAME = re.compile(r"fio_(bw|iops|clat_hist)\.([1-9][0-9]*)\.log")
LOG_KINDS = ("bw", "iops", "clat_hist")


def log_options(interval: int, prefix: str) -> dict[str, str]:
    return {
        "write_bw_log": prefix,
        "write_iops_log": prefix,
        "write_hist_log": prefix,
        "log_avg_msec": str(interval),
        "log_hist_msec": str(interval),
        "bwavgtime": str(interval),
        "iopsavgtime": str(interval),
        "log_hist_coarseness": "0",
        "clat_percentiles": "1",
        "per_job_logs": "1",
        "log_alternate_epoch": "1",
        "log_alternate_epoch_clock_id": "1",  # Linux CLOCK_MONOTONIC
    }


def check_options(options: dict[str, str], expected: dict[str, str]) -> None:
    for key, value in options.items():
        if key == "log_unix_epoch":
            key = "log_alternate_epoch"
        if key in ("log_window_value", "log_max_value") and value in ("both", "2"):
            raise ValueError("fio interval logging requires one value per window")
        if key == "unified_rw_reporting" and value in ("mixed", "1", ""):
            raise ValueError("fio interval logging requires separate I/O directions")
        if key in expected and value != expected[key]:
            raise ValueError(f"fio interval logging controls {key}")
        if (
            key
            in ("group_reporting", "log_store_compressed", "disable_clat", "disable_bw_measurement")
            and value != "0"
        ):
            raise ValueError(f"fio interval logging requires {key}=0")
        if key == "stats" and value == "0":
            raise ValueError("fio interval logging requires stats=1")


def check_files(directory: Path, count: int, *, complete: bool = True) -> None:
    expected = {f"fio_{kind}.{i}.log" for i in range(1, count + 1) for kind in LOG_KINDS}
    found = {p.name for p in directory.glob("fio_*.log") if LOG_NAME.fullmatch(p.name)}
    if found - expected or (complete and expected - found):
        raise ValueError(
            f"fio job/log mismatch, check group_reporting and per_job_logs: {sorted(expected ^ found)}"
        )
