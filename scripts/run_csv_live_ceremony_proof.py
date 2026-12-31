#!/usr/bin/env python3
"""Live-run proof: vote-close CSV + ceremony CEREMONY_AUTO_SEED=0 on same DB.

1. Fixture votes close → sheet-shaped CSV (titles, Average Weight, per-voter scores).
2. Ceremony starts with CEREMONY_AUTO_SEED=0 against that DB and does not wipe votes;
   Discord ranks are visible via ceremony.db.ranked_tasks.

Usage (from repo root):
  python3 scripts/run_csv_live_ceremony_proof.py
  python3 scripts/run_csv_live_ceremony_proof.py --out /tmp/csv-live-ceremony-proof.txt
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import db_manager
from db_manager import (
    clear_endgame_tables,
    freeze_endgame_tasks,
    get_ceremony_state,
    init_db,
    list_endgame_tasks,
    load_all_difficulty_votes,
    set_ceremony_state,
    upsert_difficulty_vote,
)
from endgame_flow import VOTES_IN_MESSAGE, try_close_voting
from endgame_scoring import WEIGHT_PERCENT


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
            100: _Obj(
                name="Agent Avery",
                email="a@x",
                partner="Sam",
                playing=True,
                is_agent=True,
                tasks=[101, 102, 103],
            ),
            200: _Obj(
                name="Maya",
                email="m@x",
                partner="Jordan",
                playing=True,
                is_agent=False,
                tasks=[101],
            ),
            300: _Obj(
                name="Jordan",
                email="j@x",
                partner="Maya",
                playing=True,
                is_agent=False,
                tasks=[102],
            ),
        }
        self.missions = {
            101: _Obj(
                title="Leave a peppermint trail",
                details="Plant peppermints.",
                submitter=200,
                task_eligible=True,
                selected=True,
            ),
            102: _Obj(
                title="The stolen ornament",
                details="Borrow an ornament.",
                submitter=300,
                task_eligible=True,
                selected=True,
            ),
            103: _Obj(
                title="Whisper the code phrase",
                details="Get three people to say it.",
                submitter=100,
                task_eligible=True,
                selected=True,
            ),
        }


FIXTURE_VOTES = {
    100: {101: 10, 102: 20, 103: 70},
    200: {101: 40, 102: 40, 103: 20},
    300: {101: 25, 102: 25, 103: 50},
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="", help="Transcript path")
    args = parser.parse_args()
    lines: list[str] = []

    def log(msg: str) -> None:
        print(msg)
        lines.append(msg)

    tmp = tempfile.NamedTemporaryFile(prefix="sas_live_", suffix=".db", delete=False)
    tmp.close()
    db_path = tmp.name
    csv_out = Path(tempfile.mkdtemp()) / "endgame_scores.csv"

    db_manager.DB_FILE = db_path
    os.environ["CEREMONY_DB"] = db_path
    os.environ["CEREMONY_AUTO_SEED"] = "0"
    os.environ["ENDGAME_CSV_PATH"] = str(csv_out)

    log(f"PROOF_DB={db_path}")
    log(f"ENDGAME_CSV_PATH={csv_out}")
    log("CEREMONY_AUTO_SEED=0")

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

    result = None
    for voter_id in [100, 200, 300]:
        for tid, score in FIXTURE_VOTES[voter_id].items():
            upsert_difficulty_vote(voter_id, tid, score)
            log(f"Recorded vote voter={voter_id} task={tid} raw={score}")
        result = try_close_voting(bot)
        if result is None:
            log(f"After voter {voter_id}: voting still open")

    assert result is not None
    assert result["announcement"] == VOTES_IN_MESSAGE
    log(f"ANNOUNCEMENT={result['announcement']}")

    expected = {
        101: round(((0.10 + 0.40 + 0.25) / 3) * WEIGHT_PERCENT, 1),
        102: round(((0.20 + 0.40 + 0.25) / 3) * WEIGHT_PERCENT, 1),
        103: round(((0.70 + 0.20 + 0.50) / 3) * WEIGHT_PERCENT, 1),
    }

    csv_file = Path(result["csv_path"])
    assert csv_file.is_file(), csv_file
    with csv_file.open(encoding="utf-8", newline="") as f:
        table = list(csv.reader(f))
    log(f"CSV_PATH={csv_file}")
    log(f"CSV_HEADER={table[0]}")
    assert table[0][0] == "Task Title"
    assert table[0][1] == "Average Weight"
    for name in ("Agent Avery", "Maya", "Jordan"):
        assert f"Points from {name}" in table[0], table[0]
    assert table[0][-2:] == ["Selector Completed", "Agent Completed"]
    titles = [r[0] for r in table[1:]]
    assert titles == [
        "Leave a peppermint trail",
        "The stolen ornament",
        "Whisper the code phrase",
    ]
    avgs = [float(r[1]) for r in table[1:]]
    assert avgs == [expected[101], expected[102], expected[103]], avgs
    # raw voter cells are integers
    for r in table[1:]:
        for cell in r[2:-2]:
            assert str(cell).isdigit(), cell
    log("PROOF_OK csv_vote_close")

    votes_before = load_all_difficulty_votes()
    assert len(votes_before) == 3
    vote_count_before = sum(len(v) for v in votes_before.values())
    assert vote_count_before == 9
    log(f"votes_before_ceremony_start voters={len(votes_before)} cells={vote_count_before}")

    # Simulate ceremony startup with CEREMONY_AUTO_SEED=0 (init_schema only).
    # Do not call ceremony.seed(reset=True) — that would unlink the shared DB.
    assert os.getenv("CEREMONY_AUTO_SEED") == "0"
    from ceremony.db import connect, get_state, init_schema, mark_assignee, ranked_tasks

    init_schema()  # same branch as ceremony.app on_startup when AUTO_SEED is false
    conn = connect()
    try:
        state = get_state(conn)
        ranked = ranked_tasks(conn)
    finally:
        conn.close()

    votes_after = load_all_difficulty_votes()
    assert votes_after == votes_before, "CEREMONY_AUTO_SEED=0 must not wipe difficulty_votes"
    tasks = list_endgame_tasks()
    assert len(tasks) == 3
    assert get_ceremony_state()["phase"] == "reveal_a"
    assert state["phase"] == "reveal_a"
    assert [t["title"] for t in ranked] == titles
    assert [float(t["display_points"]) for t in ranked] == avgs
    log(f"ceremony_ranked={[t['title'] for t in ranked]}")
    log(f"ceremony_avg_weights={[float(t['display_points']) for t in ranked]}")
    log(f"votes_intact=yes cells={sum(len(v) for v in votes_after.values())}")
    log("PROOF_OK ceremony_live_no_reseed")

    # Mark refresh updates CSV accomplishment columns
    conn = connect()
    try:
        mark_assignee(conn, 101, 1)
    finally:
        conn.close()
    from endgame_export import write_endgame_csv

    refreshed = write_endgame_csv(db_file=db_path)
    with refreshed.open(encoding="utf-8", newline="") as f:
        refreshed_rows = list(csv.reader(f))
    assert refreshed_rows[1][-2] == "TRUE", refreshed_rows[1]
    log("PROOF_OK csv_refresh_after_mark")

    # Optional HTTP check when FastAPI is installed: live app must not reseed.
    try:
        from fastapi.testclient import TestClient
        from importlib import reload
        import ceremony.app as ceremony_app

        reload(ceremony_app)
        assert ceremony_app.LIVE_DB is True
        assert ceremony_app.AUTO_SEED is False
        client = TestClient(ceremony_app.app)
        # startup already ran via TestClient; votes must still be intact
        votes_http = load_all_difficulty_votes()
        assert votes_http == votes_before
        login = client.post(
            "/login",
            data={"password": os.getenv("CEREMONY_PASSWORD", "sas-ceremony")},
            follow_redirects=False,
        )
        assert login.status_code in (303, 302), login.status_code
        board = client.get("/reveal", follow_redirects=True)
        assert board.status_code == 200
        assert "Leave a peppermint trail" in board.text
        assert "25" in board.text or "25.0" in board.text
        blocked = client.post("/reset-seed", follow_redirects=False)
        assert blocked.status_code == 403, blocked.status_code
        assert load_all_difficulty_votes() == votes_before
        log("PROOF_OK ceremony_http_live_no_wipe")
    except (ModuleNotFoundError, RuntimeError, ImportError) as exc:
        log(f"PROOF_SKIP ceremony_http ({exc})")

    log("PROOF_OK csv_and_live_ceremony")

    if args.out:
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        log(f"Wrote transcript → {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
