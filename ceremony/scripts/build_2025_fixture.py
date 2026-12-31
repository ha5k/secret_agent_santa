#!/usr/bin/env python3
"""Rebuild ceremony/fixtures/tasks_2025.json from the historical Google Sheet CSV.

Score shown in the ceremony UI is spreadsheet **Average Weight** (column K),
ranked least → most. Does not use endgame_scoring normalize/scale for display.

  python3 ceremony/scripts/build_2025_fixture.py
  python3 ceremony/scripts/build_2025_fixture.py --csv /path/to/export.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SHEET_CSV = (
    "https://docs.google.com/spreadsheets/d/"
    "1ufPRlvf4fSAovd9suHYuB-cCEdA-sro2FGPtULYTwEo/export?format=csv&gid=0"
)
OUT = Path(__file__).resolve().parents[1] / "fixtures" / "tasks_2025.json"


def load_rows(csv_path: Path | None) -> list[list[str]]:
    if csv_path:
        text = csv_path.read_text(encoding="utf-8")
    else:
        with urllib.request.urlopen(SHEET_CSV, timeout=60) as resp:
            text = resp.read().decode("utf-8")
    return list(csv.reader(text.splitlines()))


def build(rows: list[list[str]]) -> list[dict]:
    # Column K = index 10 = Average Weight
    chosen = []
    for r in rows[2:]:
        if len(r) < 12:
            continue
        if r[2].strip() != "2025":
            continue
        if r[6].strip().upper() not in ("TRUE", "1", "YES"):
            continue
        title = r[0].strip()
        if not title:
            continue
        try:
            average_weight = float(r[10] or 0)
        except ValueError:
            average_weight = 0.0
        chosen.append(
            {
                "title": title,
                "details": r[1].strip(),
                "assignee_name": r[5].strip(),
                "submitter_name": r[4].strip(),
                "selector_completed": r[7].strip().upper() in ("TRUE", "1", "YES"),
                "agent_completed": r[8].strip().upper() in ("TRUE", "1", "YES"),
                "average_weight": average_weight,
            }
        )

    chosen.sort(key=lambda c: (c["average_weight"], c["title"]))
    assignees = sorted({c["assignee_name"] for c in chosen})
    assignee_to_uid = {n: 100 + i for i, n in enumerate(assignees)}

    out = []
    for i, c in enumerate(chosen, start=1):
        out.append(
            {
                "task_id": 1000 + i,
                "assignee_user_id": assignee_to_uid[c["assignee_name"]],
                "assignee_name": c["assignee_name"],
                "title": c["title"],
                "details": c["details"],
                # UI score = Average Weight (column K)
                "display_points": c["average_weight"],
                "average_weight": c["average_weight"],
                "difficulty_rank": i,
                "assignee_accomplished": 1 if c["selector_completed"] else 0,
                "agent_accomplished": 1 if c["agent_completed"] else 0,
                "submitter_name": c["submitter_name"],
                "year": 2025,
            }
        )
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    rows = load_rows(args.csv)
    data = build(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(data)} tasks → {args.out}")
    for t in data:
        print(
            f"  {t['difficulty_rank']:2d}  avg_weight={t['average_weight']:5.1f}  "
            f"{t['assignee_name']:8s}  {t['title']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
