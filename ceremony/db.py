"""SQLite helpers for the endgame ceremony UI.

Uses ceremony-specific tables only. Does not touch missions.is_complete
(route-completion flag used by the Discord bot).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

DEFAULT_DB = Path(__file__).resolve().parent / "ceremony_seed.db"


def db_path() -> Path:
    override = os.getenv("CEREMONY_DB")
    if override:
        return Path(override)
    return DEFAULT_DB


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: Optional[sqlite3.Connection] = None) -> None:
    own = conn is None
    if own:
        conn = connect()
    assert conn is not None
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS endgame_tasks (
            task_id INTEGER PRIMARY KEY,
            assignee_user_id INTEGER,
            assignee_name TEXT NOT NULL,
            title TEXT NOT NULL,
            details TEXT NOT NULL,
            display_points REAL NOT NULL DEFAULT 0,
            difficulty_rank INTEGER NOT NULL,
            assignee_accomplished INTEGER DEFAULT NULL,
            agent_accomplished INTEGER DEFAULT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ceremony_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            phase TEXT NOT NULL,
            reveal_index INTEGER NOT NULL DEFAULT 0,
            paused INTEGER NOT NULL DEFAULT 0
        )
        """
    )

    conn.commit()
    if own:
        conn.close()


def get_state(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM ceremony_state WHERE id = 1").fetchone()
    if not row:
        return {"phase": "reveal_a", "reveal_index": 0, "paused": 0}
    return dict(row)


def set_state(
    conn: sqlite3.Connection,
    *,
    phase: Optional[str] = None,
    reveal_index: Optional[int] = None,
    paused: Optional[int] = None,
) -> dict[str, Any]:
    current = get_state(conn)
    phase = current["phase"] if phase is None else phase
    reveal_index = current["reveal_index"] if reveal_index is None else reveal_index
    paused = current["paused"] if paused is None else paused
    conn.execute(
        """
        INSERT INTO ceremony_state (id, phase, reveal_index, paused)
        VALUES (1, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            phase=excluded.phase,
            reveal_index=excluded.reveal_index,
            paused=excluded.paused
        """,
        (phase, reveal_index, paused),
    )
    conn.commit()
    return get_state(conn)


def ranked_tasks(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM endgame_tasks
        ORDER BY difficulty_rank ASC, task_id ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def task_by_rank_index(conn: sqlite3.Connection, index: int) -> Optional[dict[str, Any]]:
    tasks = ranked_tasks(conn)
    if index < 0 or index >= len(tasks):
        return None
    return tasks[index]


def mark_assignee(conn: sqlite3.Connection, task_id: int, value: int) -> None:
    conn.execute(
        "UPDATE endgame_tasks SET assignee_accomplished = ? WHERE task_id = ?",
        (value, task_id),
    )
    conn.commit()


def mark_agent(conn: sqlite3.Connection, task_id: int, value: int) -> None:
    conn.execute(
        "UPDATE endgame_tasks SET agent_accomplished = ? WHERE task_id = ?",
        (value, task_id),
    )
    conn.commit()
