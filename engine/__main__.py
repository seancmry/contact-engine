"""One command: python -m engine.

No SDK — plain Python. Knobs and bags: ../VARIABLE_SCHEMA.md
Data columns: ../SCHEMA.md
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .decide import decide_all
from .load import load_settings, load_store
from .write import write_blocked, write_plan


def main() -> None:
    # Front door for the dry run.
    # args.settings / args.data / args.output = folder paths (defaults = this task folder).
    # Flow: load settings → load CSVs into Store → decide every contact → write outputs.
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Platform contact engine dry run")
    parser.add_argument(
        "--settings",
        type=Path,
        default=root / "settings.json",
        help="Path to settings.json",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=root / "data",
        help="Path to data directory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "output",
        help="Path to output directory",
    )
    args = parser.parse_args()

    settings = load_settings(args.settings)
    store = load_store(args.data, settings)
    rows, blocked_lines = decide_all(store)
    write_plan(args.output / "plan.csv", rows)
    write_blocked(args.output / "blocked.log", blocked_lines)

    # Quick sanity counts for the terminal (not written to the CSV).
    enters = sum(1 for r in rows if r["action"] == "enter")
    blocked = sum(1 for r in rows if r["blocked_by"])
    no_send = sum(1 for r in rows if r["action"] == "no_send")
    print(
        f"Wrote {len(rows)} rows to {args.output / 'plan.csv'} "
        f"(enter={enters}, no_send={no_send}, blocked={blocked}). "
        f"send_enabled={settings.get('send_enabled')}"
    )


if __name__ == "__main__":
    main()
