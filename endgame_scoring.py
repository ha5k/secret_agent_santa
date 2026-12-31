"""Pure endgame difficulty aggregation (no Discord / DB I/O).

Matches spreadsheet **Average Weight** (column K) on the frozen/chosen task set:

  Average Weight =
      mean_over_voters( score(task) / sum(that voter’s scores across frozen tasks) )
      × 100

Rank least → most difficult on that average-weight percent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

# Percent scale for Average Weight (sheet col K).
WEIGHT_PERCENT = 100

# Back-compat alias (old sum×1000 path removed).
DISPLAY_SCALE = WEIGHT_PERCENT


@dataclass(frozen=True)
class RankedTask:
    task_id: int
    difficulty_share: float  # mean normalized weight in [0, 1]
    display_points: float  # Average Weight percent (mean × 100)
    difficulty_rank: int  # 1 = least difficult


def compute_difficulty(
    votes: Mapping[int, Mapping[int, int]],
    task_ids: Sequence[int],
    *,
    weight_percent: float = WEIGHT_PERCENT,
) -> list[RankedTask]:
    """
    votes: {voter_id: {task_id: raw_score}}
    task_ids: frozen endgame task ids (every voter must score each)

    display_points = mean_over_voters(normalized weight) × weight_percent
    """
    if not task_ids:
        return []

    task_list = list(task_ids)
    if not votes:
        raise ValueError("At least one voter is required")

    n_voters = len(votes)
    share_sums: dict[int, float] = {tid: 0.0 for tid in task_list}

    for voter_id, scores in votes.items():
        missing = [tid for tid in task_list if tid not in scores]
        if missing:
            raise ValueError(f"Voter {voter_id} missing scores for tasks {missing}")

        total = 0
        for tid in task_list:
            raw = int(scores[tid])
            if raw < 1 or raw > 100:
                raise ValueError(
                    f"Voter {voter_id} score {raw} for task {tid} out of range 1–100"
                )
            total += raw

        if total <= 0:
            raise ValueError(f"Voter {voter_id} has non-positive score sum")

        for tid in task_list:
            share_sums[tid] += scores[tid] / total

    averages = {tid: share_sums[tid] / n_voters for tid in task_list}

    # Rank least → most; ties broken by task_id ascending
    ordered = sorted(task_list, key=lambda tid: (averages[tid], tid))
    ranked: list[RankedTask] = []
    for rank, tid in enumerate(ordered, start=1):
        avg = averages[tid]
        ranked.append(
            RankedTask(
                task_id=tid,
                difficulty_share=avg,
                display_points=round(avg * weight_percent, 1),
                difficulty_rank=rank,
            )
        )
    return ranked


def votes_complete(
    votes: Mapping[int, Mapping[int, int]],
    voter_ids: Iterable[int],
    task_ids: Sequence[int],
) -> bool:
    """True when every required voter has a 1–100 score for every task."""
    task_list = list(task_ids)
    for vid in voter_ids:
        scores = votes.get(vid) or {}
        for tid in task_list:
            if tid not in scores:
                return False
            raw = int(scores[tid])
            if raw < 1 or raw > 100:
                return False
    return True
