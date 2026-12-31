# Scripts

## Endgame vote proof (no Discord)

Live-run fixture that records 1–100 votes into a temp SQLite DB, computes
**Average Weight %** (`mean(normalized)×100`), writes ranked `display_points`
onto `endgame_tasks`, and prints the main-channel “votes are in” announcement
when the last required voter finishes.

```bash
# from repo root
python3 -m unittest tests.test_endgame_scoring -v
python3 scripts/run_endgame_vote_proof.py --out /tmp/endgame-vote-proof.txt
```
