"""Seed a projector-ready SQLite file with ~10 fake endgame tasks.

Run:  python -m ceremony.seed
Or:   python ceremony/seed.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow `python ceremony/seed.py` from repo root
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ceremony.db import connect, db_path, init_schema, set_state

# Pre-ranked least → most difficult with scaled display points
# (as if Discord votes were already aggregated).
SEED_TASKS = [
    {
        "task_id": 101,
        "assignee_user_id": 1,
        "assignee_name": "Maya",
        "title": "Leave a peppermint trail",
        "details": "Plant a discreet trail of peppermints from the kitchen to the tree without being noticed.",
        "display_points": 42,
        "difficulty_rank": 1,
    },
    {
        "task_id": 102,
        "assignee_user_id": 2,
        "assignee_name": "Jordan",
        "title": "The stolen ornament",
        "details": "Borrow one ornament, photograph it somewhere unexpected, then return it before anyone panics.",
        "display_points": 58,
        "difficulty_rank": 2,
    },
    {
        "task_id": 103,
        "assignee_user_id": 3,
        "assignee_name": "Sam",
        "title": "Whisper the code phrase",
        "details": "Get three different relatives to unknowingly say “holly jolly protocol” in conversation.",
        "display_points": 71,
        "difficulty_rank": 3,
    },
    {
        "task_id": 104,
        "assignee_user_id": 4,
        "assignee_name": "Riley",
        "title": "Midnight cocoa drop",
        "details": "Deliver a thermos of cocoa to the porch elf without triggering the porch light.",
        "display_points": 86,
        "difficulty_rank": 4,
    },
    {
        "task_id": 105,
        "assignee_user_id": 5,
        "assignee_name": "Alex",
        "title": "Rewrite the grocery list",
        "details": "Swap the shared grocery list for one that only contains spy-movie snacks. Document the fallout.",
        "display_points": 95,
        "difficulty_rank": 5,
    },
    {
        "task_id": 106,
        "assignee_user_id": 6,
        "assignee_name": "Casey",
        "title": "The false briefing",
        "details": "Convince someone a “mandatory family briefing” starts at 7:14 sharp. Record who shows up.",
        "display_points": 110,
        "difficulty_rank": 6,
    },
    {
        "task_id": 107,
        "assignee_user_id": 7,
        "assignee_name": "Taylor",
        "title": "Hide the jingle",
        "details": "Conceal a jingle bell on three household objects that get used daily.",
        "display_points": 128,
        "difficulty_rank": 7,
    },
    {
        "task_id": 108,
        "assignee_user_id": 8,
        "assignee_name": "Quinn",
        "title": "Operation Fireplace",
        "details": "Stage a “classified” envelope on the mantel and get someone else to open it on camera.",
        "display_points": 147,
        "difficulty_rank": 8,
    },
    {
        "task_id": 109,
        "assignee_user_id": 9,
        "assignee_name": "Avery",
        "title": "Countersurveillance carol",
        "details": "Lead a carol where every third word is replaced with a color code. Survive the harmony.",
        "display_points": 168,
        "difficulty_rank": 9,
    },
    {
        "task_id": 110,
        "assignee_user_id": 10,
        "assignee_name": "Reese",
        "title": "The year-end dead drop",
        "details": "Move a sealed envelope through three unwitting couriers and retrieve it at the tree.",
        "display_points": 196,
        "difficulty_rank": 10,
    },
]


def seed(reset: bool = True) -> Path:
    path = db_path()
    if reset and path.exists():
        path.unlink()

    conn = connect()
    init_schema(conn)
    conn.execute("DELETE FROM endgame_tasks")
    conn.execute("DELETE FROM ceremony_state")

    for t in SEED_TASKS:
        conn.execute(
            """
            INSERT INTO endgame_tasks (
                task_id, assignee_user_id, assignee_name, title, details,
                display_points, difficulty_rank,
                assignee_accomplished, agent_accomplished
            ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                t["task_id"],
                t["assignee_user_id"],
                t["assignee_name"],
                t["title"],
                t["details"],
                t["display_points"],
                t["difficulty_rank"],
            ),
        )

    set_state(conn, phase="reveal_a", reveal_index=0, paused=0)
    conn.commit()
    conn.close()
    print(f"Seeded {len(SEED_TASKS)} tasks → {path}")
    return path


if __name__ == "__main__":
    seed()
