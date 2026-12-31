"""Unit tests for sheet-shaped endgame CSV export."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from endgame_export import build_csv_table, ordered_voter_ids, write_endgame_csv


class TestEndgameExport(unittest.TestCase):
    def test_headers_mirror_sheet_and_include_voter_columns(self):
        tasks = [
            {
                "task_id": 101,
                "title": "Leave a peppermint trail",
                "display_points": 25.0,
                "assignee_accomplished": 1,
                "agent_accomplished": 0,
            },
            {
                "task_id": 102,
                "title": "The stolen ornament",
                "display_points": 28.3,
                "assignee_accomplished": None,
                "agent_accomplished": None,
            },
        ]
        votes = {
            100: {101: 10, 102: 20},
            200: {101: 40, 102: 40},
        }
        names = {100: "Agent Avery", 200: "Maya"}
        headers, rows = build_csv_table(tasks, votes, names)

        self.assertEqual(headers[0], "Task Title")
        self.assertEqual(headers[1], "Average Weight")
        self.assertIn("Points from Agent Avery", headers)
        self.assertIn("Points from Maya", headers)
        self.assertEqual(headers[-2], "Selector Completed")
        self.assertEqual(headers[-1], "Agent Completed")

        self.assertEqual(rows[0][0], "Leave a peppermint trail")
        self.assertEqual(rows[0][1], 25.0)
        # Voter columns sorted by name: Agent Avery, Maya
        self.assertEqual(rows[0][2], 10)
        self.assertEqual(rows[0][3], 40)
        self.assertEqual(rows[0][4], "TRUE")
        self.assertEqual(rows[0][5], "FALSE")
        self.assertEqual(rows[1][4], "")
        self.assertEqual(rows[1][5], "")

    def test_ordered_voter_ids_stable_by_name(self):
        votes = {2: {}, 1: {}}
        names = {1: "Zed", 2: "Ann"}
        self.assertEqual(ordered_voter_ids(votes, names), [2, 1])

    def test_write_endgame_csv_roundtrip(self):
        import db_manager
        from db_manager import (
            clear_endgame_tables,
            freeze_endgame_tasks,
            init_db,
            persist_ranked_scores,
            upsert_difficulty_vote,
        )
        from endgame_scoring import RankedTask

        tmp = tempfile.NamedTemporaryFile(prefix="sas_csv_", suffix=".db", delete=False)
        tmp.close()
        db_manager.DB_FILE = tmp.name
        init_db()
        clear_endgame_tables()
        freeze_endgame_tasks(
            [
                {
                    "task_id": 101,
                    "assignee_user_id": 200,
                    "assignee_name": "Maya",
                    "title": "Leave a peppermint trail",
                    "details": "x",
                    "display_points": 0,
                    "difficulty_rank": 0,
                },
                {
                    "task_id": 102,
                    "assignee_user_id": 300,
                    "assignee_name": "Jordan",
                    "title": "The stolen ornament",
                    "details": "y",
                    "display_points": 0,
                    "difficulty_rank": 0,
                },
            ]
        )
        upsert_difficulty_vote(100, 101, 10)
        upsert_difficulty_vote(100, 102, 90)
        upsert_difficulty_vote(200, 101, 50)
        upsert_difficulty_vote(200, 102, 50)
        persist_ranked_scores(
            [
                RankedTask(101, 0.3, 30.0, 1),
                RankedTask(102, 0.7, 70.0, 2),
            ]
        )

        out = Path(tempfile.mkdtemp()) / "scores.csv"
        written = write_endgame_csv(
            out,
            db_file=tmp.name,
            voter_names={100: "Avery", 200: "Maya"},
        )
        self.assertTrue(written.is_file())
        with written.open(encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0][0], "Task Title")
        self.assertEqual(rows[0][1], "Average Weight")
        self.assertIn("Points from Avery", rows[0])
        self.assertIn("Points from Maya", rows[0])
        titles = [r[0] for r in rows[1:]]
        self.assertEqual(titles, ["Leave a peppermint trail", "The stolen ornament"])
        self.assertEqual(float(rows[1][1]), 30.0)
        self.assertEqual(float(rows[2][1]), 70.0)


if __name__ == "__main__":
    unittest.main()
