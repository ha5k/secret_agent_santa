#!/usr/bin/env python3
"""Live-run proof for endgame voting + scoring (no Discord connection).

Creates a temp SQLite DB, freezes endgame tasks, records fixture votes,
and on the last required vote writes Average Weight % display_points
(mean of per-voter normalized weights × 100) and prints the main-channel
announcement text.

Usage (from repo root):
  python3 scripts/run_endgame_vote_proof.py
  python3 scripts/run_endgame_vote_proof.py --out /tmp/endgame-vote-proof.txt
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import db_manager
from db_manager import (
    get_ceremony_state,
    init_db,
    list_endgame_tasks,
    persist_ranked_scores,
    set_ceremony_state,
    upsert_difficulty_vote,
    freeze_endgame_tasks,
    clear_endgame_tables,
    load_all_difficulty_votes,
)
from endgame_flow import VOTES_IN_MESSAGE, try_close_voting
from endgame_scoring import WEIGHT_PERCENT, compute_difficulty


class _Obj:
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


class FakeBot:
    def __init__(self):
        self.game = _Obj(
            status="Endgame",
            expected_players=3,
            actual_players=3,
            game_channel=999001,
            sas_ident=100,
        )
        self.family = {
            100: _Obj(name="Agent Avery", email="a@x", partner="Sam", playing=True,
                      is_agent=True, tasks=[101, 102, 103]),
            200: _Obj(name="Maya", email="m@x", partner="Jordan", playing=True,
                      is_agent=False, tasks=[101]),
            300: _Obj(name="Jordan", email="j@x", partner="Maya", playing=True,
                      is_agent=False, tasks=[102]),
        }
        # 103 lives on the agent list only → Unknown assignee is fine for proof
        self.missions = {
            101: _Obj(title="Leave a peppermint trail", details="Plant peppermints.",
                      submitter=200, task_eligible=True, selected=True),
            102: _Obj(title="The stolen ornament", details="Borrow an ornament.",
                      submitter=300, task_eligible=True, selected=True),
            103: _Obj(title="Whisper the code phrase", details="Get three people to say it.",
                      submitter=100, task_eligible=True, selected=True),
        }


# Fixture votes (1–100) — same numbers as unit test intent
FIXTURE_VOTES = {
    100: {101: 10, 102: 20, 103: 70},  # agent
    200: {101: 40, 102: 40, 103: 20},  # Maya
    300: {101: 25, 102: 25, 103: 50},  # Jordan
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out",
        default="",
        help="Optional path to write the full proof transcript",
    )
    args = parser.parse_args()

    lines: list[str] = []

    def log(msg: str) -> None:
        print(msg)
        lines.append(msg)

    tmp = tempfile.NamedTemporaryFile(prefix="sas_endgame_", suffix=".db", delete=False)
    tmp.close()
    db_path = tmp.name
    os.environ["CEREMONY_DB"] = db_path  # unused by db_manager; set for clarity
    db_manager.DB_FILE = db_path

    log(f"PROOF_DB={db_path}")
    init_db()
    clear_endgame_tables()

    bot = FakeBot()
    rows = []
    for tid in bot.family[100].tasks:
        m = bot.missions[tid]
        assignee_id, assignee_name = (None, "Unknown")
        for uid, p in bot.family.items():
            if uid == 100:
                continue
            if tid in p.tasks:
                assignee_id, assignee_name = uid, p.name
                break
        rows.append(
            {
                "task_id": tid,
                "assignee_user_id": assignee_id,
                "assignee_name": assignee_name,
                "title": m.title,
                "details": m.details,
                "display_points": 0,
                "difficulty_rank": 0,
            }
        )
    freeze_endgame_tasks(rows)
    set_ceremony_state(phase="voting", reveal_index=0, paused=0)
    log(f"Frozen tasks: {[r['task_id'] for r in rows]}")

    announcement = None
    voter_order = [100, 200, 300]
    task_ids = [101, 102, 103]

    for i, voter_id in enumerate(voter_order):
        for tid, score in FIXTURE_VOTES[voter_id].items():
            upsert_difficulty_vote(voter_id, tid, score)
            log(f"Recorded vote voter={voter_id} task={tid} raw={score}")

        # After each voter's full ballot, try close
        result = try_close_voting(bot)
        if result is None:
            log(f"After voter {voter_id}: voting still open")
            continue

        announcement = result["announcement"]
        log(f"LAST_VOTE_TRIGGERED_CLOSE voter={voter_id}")
        log(f"ANNOUNCEMENT={announcement}")
        assert announcement == VOTES_IN_MESSAGE
        assert i == len(voter_order) - 1, "Should only close on the last required voter"

    assert announcement, "Expected votes-in announcement after last voter"

    tasks = list_endgame_tasks()
    votes = load_all_difficulty_votes()
    ranked = compute_difficulty(votes, task_ids)

    log("FORMULA=mean_over_voters(score/sum_frozen)×100  (Average Weight %)")
    log("RANKED_ENDGAME_TASKS:")
    for t in sorted(tasks, key=lambda x: x["difficulty_rank"]):
        log(
            f"  rank={t['difficulty_rank']} task_id={t['task_id']} "
            f"title={t['title']!r} display_points={t['display_points']} "
            f"(avg_weight_percent)"
        )

    # Explicit expected means for this fixture (3 voters)
    # 100: 0.10/0.20/0.70; 200: 0.40/0.40/0.20; 300: 0.25/0.25/0.50
    expected = {
        101: round(((0.10 + 0.40 + 0.25) / 3) * WEIGHT_PERCENT, 1),  # 25.0
        102: round(((0.20 + 0.40 + 0.25) / 3) * WEIGHT_PERCENT, 1),  # 28.3
        103: round(((0.70 + 0.20 + 0.50) / 3) * WEIGHT_PERCENT, 1),  # 46.7
    }
    old_sum_scale = {101: 750.0, 102: 850.0, 103: 1400.0}  # former sum×1000

    for r in ranked:
        log(
            f"CHECK task={r.task_id} display_points={r.display_points} "
            f"expected_mean_x100={expected[r.task_id]} "
            f"not_old_sum_x1000={old_sum_scale[r.task_id]}"
        )
        assert r.display_points == expected[r.task_id], (
            f"task {r.task_id}: got {r.display_points}, want mean×100={expected[r.task_id]}"
        )
        assert r.display_points != old_sum_scale[r.task_id], (
            "display_points must not use obsolete sum×1000 scaling"
        )

    assert [r.task_id for r in ranked] == [101, 102, 103], "rank least→most by avg weight"

    for r, t in zip(ranked, sorted(tasks, key=lambda x: x["difficulty_rank"])):
        assert r.task_id == t["task_id"]
        assert float(t["display_points"]) == float(r.display_points)
        assert r.difficulty_rank == int(t["difficulty_rank"])

    log(f"ceremony_phase={get_ceremony_state()['phase']}")

    # CSV written on vote-close
    import csv as csv_mod

    csv_file = Path(result["csv_path"]) if result and result.get("csv_path") else None
    assert csv_file and csv_file.is_file(), f"Expected CSV after vote-close, got {csv_file}"
    log(f"CSV_PATH={csv_file}")
    with csv_file.open(encoding="utf-8", newline="") as f:
        csv_rows = list(csv_mod.reader(f))
    header = csv_rows[0]
    log(f"CSV_HEADER={header}")
    assert header[0] == "Task Title"
    assert header[1] == "Average Weight"
    assert "Points from Agent Avery" in header
    assert "Points from Maya" in header
    assert "Points from Jordan" in header
    assert header[-2] == "Selector Completed"
    assert header[-1] == "Agent Completed"
    body = csv_rows[1:]
    titles = [r[0] for r in body]
    assert titles == [
        "Leave a peppermint trail",
        "The stolen ornament",
        "Whisper the code phrase",
    ], titles
    avgs = [float(r[1]) for r in body]
    assert avgs == [expected[101], expected[102], expected[103]], avgs
    # Per-voter raw scores present (columns after Average Weight)
    for r in body:
        assert all(str(cell).isdigit() for cell in r[2:-2]), r
    log("PROOF_OK csv_titles_avg_weights_per_voter")
    log("PROOF_OK average_weight_percent")

    if args.out:
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        log(f"Wrote transcript → {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
