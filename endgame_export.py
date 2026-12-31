"""Sheet-shaped CSV export for endgame difficulty votes.

Mirrors the historical scores spreadsheet columns where sensible:

  Task Title | Average Weight | Points from {Voter}… | Selector Completed | Agent Completed

Written when Discord voting closes (“Votes are in!”) and refreshed when
ceremony marks change. Path defaults to ``exports/endgame_scores.csv``
(override with ``ENDGAME_CSV_PATH``).
"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

DEFAULT_CSV_REL = Path("exports") / "endgame_scores.csv"


def csv_path(override: Optional[os.PathLike | str] = None) -> Path:
    if override is not None:
        return Path(override)
    env = os.getenv("ENDGAME_CSV_PATH")
    if env:
        return Path(env)
    return Path(DEFAULT_CSV_REL)


def _voter_names_sidecar(path: Path) -> Path:
    return path.with_name(path.stem + ".voters.json")


def _load_saved_voter_names(path: Path) -> dict[int, str]:
    side = _voter_names_sidecar(path)
    if not side.is_file():
        return {}
    try:
        raw = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: dict[int, str] = {}
    for k, v in (raw or {}).items():
        try:
            out[int(k)] = str(v)
        except (TypeError, ValueError):
            continue
    return out


def _save_voter_names(path: Path, names: Mapping[int, str]) -> None:
    side = _voter_names_sidecar(path)
    payload = {str(int(k)): str(v) for k, v in names.items()}
    side.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _connect(db_file: Optional[os.PathLike | str] = None) -> sqlite3.Connection:
    if db_file is not None:
        path = str(db_file)
    else:
        # Prefer shared ceremony/bot path when set; else db_manager default.
        path = os.getenv("CEREMONY_DB") or None
        if path is None:
            import db_manager

            path = db_manager.DB_FILE
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def load_player_names(conn: sqlite3.Connection) -> dict[int, str]:
    """Best-effort names from players table (live bot DB)."""
    try:
        rows = conn.execute("SELECT user_id, name FROM players").fetchall()
    except sqlite3.Error:
        return {}
    return {int(r["user_id"]): (r["name"] or str(r["user_id"])) for r in rows}


def load_tasks_and_votes(
    conn: sqlite3.Connection,
) -> tuple[list[dict[str, Any]], dict[int, dict[int, int]]]:
    tasks = [
        dict(r)
        for r in conn.execute(
            """
            SELECT * FROM endgame_tasks
            ORDER BY difficulty_rank ASC, task_id ASC
            """
        ).fetchall()
    ]
    votes: dict[int, dict[int, int]] = {}
    try:
        for r in conn.execute(
            "SELECT voter_id, task_id, raw_score FROM difficulty_votes"
        ).fetchall():
            votes.setdefault(int(r["voter_id"]), {})[int(r["task_id"])] = int(
                r["raw_score"]
            )
    except sqlite3.Error:
        # Seed-only ceremony DB may lack difficulty_votes.
        pass
    return tasks, votes


def _yn(value: Any) -> str:
    if value is None:
        return ""
    return "TRUE" if int(value) else "FALSE"


def _voter_column(name: str) -> str:
    name = (name or "").strip() or "Unknown"
    return f"Points from {name}"


def ordered_voter_ids(
    votes: Mapping[int, Mapping[int, int]],
    voter_names: Mapping[int, str],
    prefer: Optional[Sequence[int]] = None,
) -> list[int]:
    ids = set(votes.keys())
    if prefer:
        ids.update(int(v) for v in prefer)
    return sorted(
        ids,
        key=lambda vid: (
            (voter_names.get(vid) or str(vid)).lower(),
            vid,
        ),
    )


def build_csv_table(
    tasks: Sequence[Mapping[str, Any]],
    votes: Mapping[int, Mapping[int, int]],
    voter_names: Mapping[int, str],
    *,
    voter_order: Optional[Sequence[int]] = None,
) -> tuple[list[str], list[list[Any]]]:
    """Return (headers, rows) in sheet-shaped layout."""
    voters = list(voter_order) if voter_order is not None else ordered_voter_ids(
        votes, voter_names
    )
    headers = (
        ["Task Title", "Average Weight"]
        + [_voter_column(voter_names.get(vid, str(vid))) for vid in voters]
        + ["Selector Completed", "Agent Completed"]
    )
    rows: list[list[Any]] = []
    for t in tasks:
        tid = int(t["task_id"])
        avg = t.get("display_points")
        if avg is None:
            avg = ""
        else:
            avg = float(avg)
        row: list[Any] = [t.get("title") or "", avg]
        for vid in voters:
            score = (votes.get(vid) or {}).get(tid)
            row.append("" if score is None else int(score))
        row.append(_yn(t.get("assignee_accomplished")))
        row.append(_yn(t.get("agent_accomplished")))
        rows.append(row)
    return headers, rows


def write_endgame_csv(
    path: Optional[os.PathLike | str] = None,
    *,
    db_file: Optional[os.PathLike | str] = None,
    voter_names: Optional[Mapping[int, str]] = None,
    prefer_voter_ids: Optional[Sequence[int]] = None,
) -> Path:
    """Load endgame snapshot + votes from SQLite and write the CSV.

    Returns the absolute path written.
    """
    out = csv_path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    conn = _connect(db_file)
    try:
        tasks, votes = load_tasks_and_votes(conn)
        # Prefer explicit names, then players table, then prior export sidecar.
        names: dict[int, str] = dict(_load_saved_voter_names(out))
        names.update(load_player_names(conn))
        if voter_names:
            names.update({int(k): str(v) for k, v in voter_names.items()})
        for vid in votes:
            names.setdefault(int(vid), str(vid))
        headers, rows = build_csv_table(
            tasks,
            votes,
            names,
            voter_order=ordered_voter_ids(votes, names, prefer_voter_ids),
        )
    finally:
        conn.close()

    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)

    _save_voter_names(out, names)
    return out.resolve()
