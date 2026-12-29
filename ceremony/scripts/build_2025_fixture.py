#!/usr/bin/env python3
"""Rebuild ceremony/fixtures/tasks_2025.json from the historical Google Sheet CSV.

Default source URL exports gid=0 as CSV. Requires network.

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

from endgame_scoring import compute_difficulty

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
    voters = [v for v in rows[0][12:] if v]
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
        votes = {}
        for i, name in enumerate(voters):
            raw = r[12 + i].strip() if 12 + i < len(r) else ""
            if not raw:
                continue
            try:
                votes[name] = int(float(raw))
            except ValueError:
                continue
        chosen.append(
            {
                "title": title,
                "details": r[1].strip(),
                "assignee_name": r[5].strip(),
                "submitter_name": r[4].strip(),
                "selector_completed": r[7].strip().upper() in ("TRUE", "1", "YES"),
                "agent_completed": r[8].strip().upper() in ("TRUE", "1", "YES"),
                "votes": votes,
            }
        )

    assignees = sorted({c["assignee_name"] for c in chosen})
    assignee_to_uid = {n: 100 + i for i, n in enumerate(assignees)}
    for i, c in enumerate(chosen):
        c["task_id"] = 1001 + i

    name_to_vid = {
        n: i + 1 for i, n in enumerate(sorted({n for c in chosen for n in c["votes"]}))
    }
    votes_by_voter: dict[int, dict[int, int]] = {}
    for c in chosen:
        for name, score in c["votes"].items():
            votes_by_voter.setdefault(name_to_vid[name], {})[c["task_id"]] = score

    task_ids = [c["task_id"] for c in chosen]
    complete = {
        vid: scores
        for vid, scores in votes_by_voter.items()
        if all(t in scores for t in task_ids)
    }
    ranked = {r.task_id: r for r in compute_difficulty(complete, task_ids)}

    out = []
    for c in chosen:
        r = ranked[c["task_id"]]
        out.append(
            {
                "task_id": c["task_id"],
                "assignee_user_id": assignee_to_uid[c["assignee_name"]],
                "assignee_name": c["assignee_name"],
                "title": c["title"],
                "details": c["details"],
                "display_points": r.display_points,
                "difficulty_rank": r.difficulty_rank,
                "assignee_accomplished": 1 if c["selector_completed"] else 0,
                "agent_accomplished": 1 if c["agent_completed"] else 0,
                "submitter_name": c["submitter_name"],
                "year": 2025,
            }
        )
    out.sort(key=lambda x: x["difficulty_rank"])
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
        print(f"  {t['difficulty_rank']:2d}  {t['display_points']:4d}  {t['assignee_name']:8s}  {t['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
