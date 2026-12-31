"""Seed a projector-ready SQLite file for the ceremony UI.

Profiles:
  2025  — real chosen 2025 tasks/players from fixtures/tasks_2025.json (default)
  demo  — fictional placeholder tasks

Run:
  python3 -m ceremony.seed
  CEREMONY_SEED=demo python3 -m ceremony.seed
  CEREMONY_CLEAR_MARKS=1 python3 -m ceremony.seed   # 2025 tasks, blank Yes/No
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ceremony.db import connect, db_path, init_schema, set_state

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# Fictional fallback when CEREMONY_SEED=demo
DEMO_TASKS = [
    {
        "task_id": 101,
        "assignee_user_id": 1,
        "assignee_name": "Maya",
        "title": "Leave a peppermint trail",
        "details": "Plant a discreet trail of peppermints from the kitchen to the tree without being noticed.",
        "display_points": 42,
        "difficulty_rank": 1,
        "assignee_accomplished": None,
        "agent_accomplished": None,
    },
    {
        "task_id": 102,
        "assignee_user_id": 2,
        "assignee_name": "Jordan",
        "title": "The stolen ornament",
        "details": "Borrow one ornament, photograph it somewhere unexpected, then return it before anyone panics.",
        "display_points": 58,
        "difficulty_rank": 2,
        "assignee_accomplished": None,
        "agent_accomplished": None,
    },
    {
        "task_id": 103,
        "assignee_user_id": 3,
        "assignee_name": "Sam",
        "title": "Whisper the code phrase",
        "details": "Get three different relatives to unknowingly say “holly jolly protocol” in conversation.",
        "display_points": 71,
        "difficulty_rank": 3,
        "assignee_accomplished": None,
        "agent_accomplished": None,
    },
]


def load_2025_tasks() -> list[dict]:
    path = FIXTURES / "tasks_2025.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    # Ensure required keys for INSERT
    out = []
    for t in data:
        out.append(
            {
                "task_id": int(t["task_id"]),
                "assignee_user_id": t.get("assignee_user_id"),
                "assignee_name": t["assignee_name"],
                "title": t["title"],
                "details": t.get("details") or "",
                "display_points": float(t["display_points"]),
                "difficulty_rank": int(t["difficulty_rank"]),
                "assignee_accomplished": t.get("assignee_accomplished"),
                "agent_accomplished": t.get("agent_accomplished"),
            }
        )
    return sorted(out, key=lambda x: x["difficulty_rank"])


def resolve_tasks(profile: str | None = None) -> tuple[str, list[dict]]:
    profile = (profile or os.getenv("CEREMONY_SEED", "2025")).strip().lower()
    if profile in ("2025", "sas2025", "live2025"):
        return "2025", load_2025_tasks()
    if profile in ("demo", "fake", "placeholder"):
        return "demo", DEMO_TASKS
    raise ValueError(f"Unknown CEREMONY_SEED profile: {profile!r} (use 2025 or demo)")


def clear_marks_enabled() -> bool:
    """When true, seed keeps tasks/weights but leaves accomplishments unset."""
    return os.getenv("CEREMONY_CLEAR_MARKS", "0").strip().lower() in ("1", "true", "yes", "on")


def seed(reset: bool = True, profile: str | None = None) -> Path:
    name, tasks = resolve_tasks(profile)
    clear_marks = clear_marks_enabled()
    path = db_path()
    if reset and path.exists():
        path.unlink()

    conn = connect()
    init_schema(conn)
    conn.execute("DELETE FROM endgame_tasks")
    conn.execute("DELETE FROM ceremony_state")

    for t in tasks:
        assignee_mark = None if clear_marks else t.get("assignee_accomplished")
        agent_mark = None if clear_marks else t.get("agent_accomplished")
        conn.execute(
            """
            INSERT INTO endgame_tasks (
                task_id, assignee_user_id, assignee_name, title, details,
                display_points, difficulty_rank,
                assignee_accomplished, agent_accomplished
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                t["task_id"],
                t.get("assignee_user_id"),
                t["assignee_name"],
                t["title"],
                t.get("details") or "",
                float(t.get("display_points") or 0),
                int(t["difficulty_rank"]),
                assignee_mark,
                agent_mark,
            ),
        )

    set_state(conn, phase="reveal_a", reveal_index=0, paused=0)
    conn.commit()
    conn.close()
    marks = "clear (null)" if clear_marks else "from fixture"
    print(f"Seeded {len(tasks)} tasks (profile={name}, marks={marks}) → {path}")
    return path


if __name__ == "__main__":
    seed()
