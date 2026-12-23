"""Render a new HTML report from exported CSV files and their JSON sidecars."""

import argparse
from pathlib import Path

from vsm.output.charts import export_charts
from vsm.processing import Dataset


def main(csv_paths: list[Path], report: Path) -> Path:
    export_charts([Dataset.from_csv(path) for path in csv_paths], report)
    return report


def cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_paths", nargs="+", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    result = main(args.csv_paths, args.report)
    print(result.resolve())


if __name__ == "__main__":
    cli()
