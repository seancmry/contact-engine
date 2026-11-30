"""Write plan.csv and the blocked log."""

from __future__ import annotations

import csv
from pathlib import Path

from .decide import PLAN_COLUMNS


def write_plan(path: Path, rows: list[dict]) -> None:
    # Write one decision row per contact to plan.csv.
    # path = output file (usually output/plan.csv)
    # rows = list of dicts with the PLAN_COLUMNS keys from decide.py
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=PLAN_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in PLAN_COLUMNS})


def write_blocked(path: Path, lines: list[str]) -> None:
    # Write the human-readable blocked log (counts header + one line per block).
    # path  = output file (usually output/blocked.log)
    # lines = plain text lines already built in decide_all
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
