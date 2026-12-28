"""Exercise the standalone evaluation tool with synthetic submissions."""

import json
import runpy
from pathlib import Path

import pytest

from vsm.skill.resources import recipes


@pytest.fixture
def evaluator():
    return runpy.run_path(str(Path(__file__).parents[1] / "scripts/evaluate_agent_skills.py"))


def test_paired_review(tmp_path, evaluator):
    root = tmp_path / "evaluation"
    evaluator["prepare"](root)
    count = len(evaluator["CASES"])
    assert len(list(root.glob("*/??/prompt.txt"))) == 2 * count
    assert "10 seconds" in (root / "B/21/prompt.txt").read_text()
    with pytest.raises(FileExistsError):
        evaluator["prepare"](root)
    scenario = root / "B/01/scenario.py"
    scenario.write_text(
        "from vsm.action.proc_stat import ProcStat as CPU\nCPU(bad=1)\nraise SystemExit"
    )
    review = root / "reviews/B/01.json"
    review.write_text(json.dumps({"verdict": "pass", "notes": ""}))
    checks = evaluator["check"](root)
    assert len(checks) == 2 * count
    assert "bad" in checks[count]["issues"][0]
    report = evaluator["report"](root, checks)
    assert "| 1 | missing | pending |" in report
    scenario.write_text("from vsm.action.proc_stat import ProcStat\nProcStat(interval=100)")
    report = evaluator["report"](root, evaluator["check"](root))
    assert "| 1 | missing | pass |" in report
    assert "1/20 passed" in report


def test_analyzer_reports_errors_and_heuristics(evaluator):
    check = evaluator["inspect_source"]
    assert check("await x()")[0].startswith("syntax")
    assert check("from vsm import MissingAction")
    assert check("import vsm.unknown")
    assert (
        len(
            check("""async def run(device):
    async with device.use(action) as capture:
        print(capture.log)
    device.do(work)
""")
        )
        == 2
    )
    for name, source in recipes():
        assert check(source) == [], name


def test_dataset_name_heuristic(evaluator):
    issues = evaluator["inspect_source"]("""
from vsm.processing import Dataset as Data, process as process_log
from pathlib import Path

async def run(processor, log, params):
    results = await process_log(processor, log, params=params)
    for dataset in results:
        print(dataset.name)
    for i, row in enumerate(results):
        print(row.name, row.data_label)
    print(results[0].name)
    saved = Data.from_csv(Path("cpu.csv"))
    print(saved.name)
    saved = Path("cpu.csv")
    print(saved.name)

def describe(row: Data):
    print(row.name)

def unrelated(row: Path):
    print(row.name)
""")
    assert len(issues) == 5
    assert all("Dataset.name" in issue for issue in issues)
