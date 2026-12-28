"""Contract for fio's per-thread interval logs."""

import json
import re
from dataclasses import dataclass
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
            key in ("log_store_compressed", "disable_clat", "disable_bw_measurement")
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


@dataclass(frozen=True)
class FioGroup:
    name: str
    group_id: int
    count: int
    first: int
    grouped: bool

    @property
    def members(self) -> range:
        return range(self.first, self.first + self.count)

    @property
    def label(self) -> str:
        unit = "job" if self.count == 1 else "jobs"
        return f"Group {self.group_id} ({self.count} {unit})"


def groups_for(result: dict, records: list[dict]) -> list[FioGroup]:
    """fio assigns contiguous one-based thread numbers in reporting order."""
    jobs = result["jobs"]
    if not jobs or not isinstance(records, list) or len(jobs) != len(records):
        raise ValueError("fio summary/group count mismatch")
    default = result.get("global options", {}).get("group_reporting", "0")
    groups = []
    first = 1
    seen = set()
    grouped_ids = set()
    for job, record in zip(jobs, records, strict=True):
        if not isinstance(record, dict) or "jobs" not in record:
            raise ValueError("invalid fio group metadata")
        count = record["jobs"]
        group_id = job["groupid"]
        if job["jobname"] != record.get("jobname") or group_id != record.get("groupid"):
            raise ValueError("fio group metadata does not match JSON summary")
        if type(count) is not int or count < 1 or type(group_id) is not int or group_id < 0:
            raise ValueError("invalid fio group ID or member count")
        flag = job.get("job options", {}).get("group_reporting", default)
        grouped = count > 1 or flag not in ("0", 0, False)
        if group_id in grouped_ids or (grouped and group_id in seen):
            raise ValueError("ambiguous fio group membership")
        if grouped:
            grouped_ids.add(group_id)
        seen.add(group_id)
        groups.append(FioGroup(job["jobname"], group_id, count, first, grouped))
        first += count
    return groups


def read_groups(path: Path, *, complete: bool) -> list[FioGroup]:
    result = json.loads(path.read_text())
    records = json.loads(path.with_name("fio_groups.json").read_text())
    groups = groups_for(result, records)
    check_files(path.parent, sum(group.count for group in groups), complete=complete)
    return groups
