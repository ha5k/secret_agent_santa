"""Unit tests for endgame_scoring.compute_difficulty (Average Weight %)."""

from __future__ import annotations

import unittest

from endgame_scoring import WEIGHT_PERCENT, compute_difficulty, votes_complete


class TestEndgameScoring(unittest.TestCase):
    def test_two_voters_average_weight_percent_and_rank(self):
        # Voter A: 10, 20, 70  → 0.1, 0.2, 0.7
        # Voter B: 40, 40, 20  → 0.4, 0.4, 0.2
        # Means: 0.25, 0.30, 0.45 → Average Weight % 25.0, 30.0, 45.0
        # (NOT sum×1000 → 500, 600, 900)
        votes = {
            1: {101: 10, 102: 20, 103: 70},
            2: {101: 40, 102: 40, 103: 20},
        }
        ranked = compute_difficulty(votes, [101, 102, 103])
        by_id = {r.task_id: r for r in ranked}

        self.assertAlmostEqual(by_id[101].difficulty_share, 0.25)
        self.assertAlmostEqual(by_id[102].difficulty_share, 0.30)
        self.assertAlmostEqual(by_id[103].difficulty_share, 0.45)

        self.assertEqual(by_id[101].difficulty_rank, 1)
        self.assertEqual(by_id[102].difficulty_rank, 2)
        self.assertEqual(by_id[103].difficulty_rank, 3)

        self.assertEqual(by_id[101].display_points, round(0.25 * WEIGHT_PERCENT, 1))
        self.assertEqual(by_id[102].display_points, round(0.30 * WEIGHT_PERCENT, 1))
        self.assertEqual(by_id[103].display_points, round(0.45 * WEIGHT_PERCENT, 1))

        # Guard against the old sum×1000 scaling
        self.assertNotEqual(by_id[101].display_points, 500)
        self.assertNotEqual(by_id[103].display_points, 900)

        self.assertEqual([r.task_id for r in ranked], [101, 102, 103])

    def test_tie_breaks_by_task_id(self):
        votes = {9: {2: 50, 1: 50}}
        ranked = compute_difficulty(votes, [2, 1])
        self.assertEqual([r.task_id for r in ranked], [1, 2])
        self.assertEqual(ranked[0].difficulty_rank, 1)
        self.assertEqual(ranked[1].difficulty_rank, 2)
        self.assertEqual(ranked[0].display_points, 50.0)

    def test_votes_complete(self):
        votes = {1: {10: 5, 11: 5}, 2: {10: 1, 11: 99}}
        self.assertTrue(votes_complete(votes, [1, 2], [10, 11]))
        self.assertFalse(votes_complete(votes, [1, 2, 3], [10, 11]))

    def test_rejects_out_of_range(self):
        with self.assertRaises(ValueError):
            compute_difficulty({1: {1: 0}}, [1])
        with self.assertRaises(ValueError):
            compute_difficulty({1: {1: 101}}, [1])

    def test_rejects_missing_task(self):
        with self.assertRaises(ValueError):
            compute_difficulty({1: {1: 50}}, [1, 2])


if __name__ == "__main__":
    unittest.main()
