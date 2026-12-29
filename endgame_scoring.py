"""Pure endgame difficulty aggregation (no Discord / DB I/O).

Normalize each voter's raw 1–100 scores by that voter's sum, sum the
normalized shares per task, rank least→most difficult, and scale to
display points.

DISPLAY_SCALE: display_points = round(difficulty_share * DISPLAY_SCALE)
so shares that sum to 1.0 across tasks become points that sum to DISPLAY_SCALE.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

DISPLAY_SCALE = 1000


@dataclass(frozen=True)
class RankedTask:
    task_id: int
    difficulty_share: float
    display_points: int
    difficulty_rank: int  # 1 = least difficult


def compute_difficulty(
    votes: Mapping[int, Mapping[int, int]],
    task_ids: Sequence[int],
    *,
    display_scale: int = DISPLAY_SCALE,
) -> list[RankedTask]:
    """
    votes: {voter_id: {task_id: raw_score}}
    task_ids: ordered list of endgame task ids (all must be scored by every voter)

    Raises ValueError if a voter is missing a task, has a non-positive sum,
    or scores fall outside 1–100.
    """
    if not task_ids:
        return []

    task_list = list(task_ids)
    if not votes:
        raise ValueError("At least one voter is required")

    shares: dict[int, float] = {tid: 0.0 for tid in task_list}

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
            shares[tid] += scores[tid] / total

    # Rank least → most; ties broken by task_id ascending (stable)
    ordered = sorted(task_list, key=lambda tid: (shares[tid], tid))
    ranked: list[RankedTask] = []
    for rank, tid in enumerate(ordered, start=1):
        share = shares[tid]
        ranked.append(
            RankedTask(
                task_id=tid,
                difficulty_share=share,
                display_points=int(round(share * display_scale)),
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
