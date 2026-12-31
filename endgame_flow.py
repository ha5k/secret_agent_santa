"""Endgame orchestration: freeze tasks, vote progress, close + announce text.

Keeps Discord I/O in sas_bot; this module is sync and DB/bot-memory facing.
"""

from __future__ import annotations

from typing import Any, Optional

from db_manager import (
    clear_endgame_tables,
    freeze_endgame_tasks,
    list_endgame_tasks,
    load_all_difficulty_votes,
    persist_ranked_scores,
    set_ceremony_state,
)
from endgame_export import write_endgame_csv
from endgame_scoring import compute_difficulty, votes_complete

VOTES_IN_MESSAGE = (
    "🗳️ **Votes are in!** Difficulty ratings are locked. "
    "Ceremony scoring is ready — least → most difficult ranks are set."
)


def voter_name_map(bot) -> dict[int, str]:
    """Discord display names for CSV 'Points from …' columns."""
    out: dict[int, str] = {}
    for uid, player in getattr(bot, "family", {}).items():
        out[int(uid)] = getattr(player, "name", None) or str(uid)
    return out


def export_scores_csv(bot=None) -> str:
    """Write/refresh the sheet-shaped endgame CSV; return absolute path."""
    import db_manager

    names = voter_name_map(bot) if bot is not None else None
    prefer = playing_voter_ids(bot) if bot is not None else None
    # Always read the bot's active SQLite (not a separate ceremony seed file).
    path = write_endgame_csv(
        db_file=db_manager.DB_FILE,
        voter_names=names,
        prefer_voter_ids=prefer,
    )
    return str(path)


def resolve_assignee(bot, task_id: int) -> tuple[Optional[int], str]:
    """Non-agent player who holds this secret task, else Unknown."""
    sas = getattr(bot.game, "sas_ident", None)
    for uid, player in bot.family.items():
        if sas is not None and uid == sas:
            continue
        if not getattr(player, "playing", False):
            continue
        if task_id in getattr(player, "tasks", []):
            return uid, getattr(player, "name", "Unknown") or "Unknown"
    # Fallback: selection_for on the mission
    mission = bot.missions.get(task_id)
    if mission is not None:
        sel = getattr(mission, "selection_for", None)
        if sel is not None and sel in bot.family and sel != sas:
            return int(sel), bot.family[sel].name
    return None, "Unknown"


def collect_endgame_task_ids(bot) -> list[int]:
    """Secret tasks on the is_agent player's task list."""
    sas = getattr(bot.game, "sas_ident", None)
    if sas is None or sas not in bot.family:
        raise ValueError("No secret agent (sas_ident) set on the game")
    agent_tasks = list(getattr(bot.family[sas], "tasks", []) or [])
    out = []
    for tid in agent_tasks:
        m = bot.missions.get(tid)
        if m is None:
            continue
        # Prefer task_eligible; still include selected agent tasks if flag missing
        if getattr(m, "task_eligible", False) or getattr(m, "selected", False):
            out.append(int(tid))
    if not out:
        # Last resort: all agent task ids
        out = [int(t) for t in agent_tasks]
    return out


def playing_voter_ids(bot) -> list[int]:
    return [
        int(uid)
        for uid, p in bot.family.items()
        if getattr(p, "playing", False)
    ]


def start_endgame(bot) -> list[dict[str, Any]]:
    """Playing → Endgame: freeze tasks, clear old votes, open voting phase."""
    task_ids = collect_endgame_task_ids(bot)
    if not task_ids:
        raise ValueError("Agent has no secret tasks to freeze for endgame")

    rows = []
    for tid in task_ids:
        m = bot.missions[tid]
        assignee_id, assignee_name = resolve_assignee(bot, tid)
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

    clear_endgame_tables()
    freeze_endgame_tasks(rows)
    set_ceremony_state(phase="voting", reveal_index=0, paused=0)
    bot.game.status = "Endgame"
    return rows


def voter_progress(voter_id: int, bot=None) -> tuple[int, int, list[int]]:
    """Returns (rated_count, total, missing_task_ids)."""
    tasks = list_endgame_tasks()
    task_ids = [t["task_id"] for t in tasks]
    from db_manager import load_voter_scores

    scores = load_voter_scores(voter_id)
    missing = [tid for tid in task_ids if tid not in scores]
    return len(task_ids) - len(missing), len(task_ids), missing


def missing_voters(bot) -> list[tuple[int, str, int, int]]:
    """List of (user_id, name, rated, total) still incomplete."""
    tasks = list_endgame_tasks()
    total = len(tasks)
    task_ids = [t["task_id"] for t in tasks]
    votes = load_all_difficulty_votes()
    incomplete = []
    for uid in playing_voter_ids(bot):
        scores = votes.get(uid, {})
        rated = sum(1 for tid in task_ids if tid in scores)
        if rated < total:
            name = bot.family[uid].name if uid in bot.family else str(uid)
            incomplete.append((uid, name, rated, total))
    return incomplete


def try_close_voting(bot) -> Optional[dict[str, Any]]:
    """
    If every playing voter has finished, aggregate, persist ranks, set phase
    reveal_a, and return a result dict including announcement text.
    Otherwise return None.
    """
    tasks = list_endgame_tasks()
    task_ids = [t["task_id"] for t in tasks]
    voters = playing_voter_ids(bot)
    votes = load_all_difficulty_votes()

    if not votes_complete(votes, voters, task_ids):
        return None

    ranked = compute_difficulty(votes, task_ids)
    persist_ranked_scores(ranked)
    set_ceremony_state(phase="reveal_a", reveal_index=0, paused=0)
    csv_file = export_scores_csv(bot)

    return {
        "announcement": VOTES_IN_MESSAGE,
        "ranked": ranked,
        "task_ids": task_ids,
        "voter_ids": voters,
        "csv_path": csv_file,
    }


def force_close_voting(bot) -> dict[str, Any]:
    """Manager override: aggregate only over complete voters (must all be complete)."""
    result = try_close_voting(bot)
    if result is None:
        incomplete = missing_voters(bot)
        names = ", ".join(f"{n} ({r}/{t})" for _, n, r, t in incomplete) or "nobody"
        raise ValueError(f"Voting incomplete: {names}")
    return result
