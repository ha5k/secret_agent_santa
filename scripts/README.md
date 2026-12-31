# Scripts

## Endgame vote proof (no Discord)

Live-run fixture that records 1–100 votes into a temp SQLite DB, computes
**Average Weight %** (`mean(normalized)×100`), writes ranked `display_points`
onto `endgame_tasks`, writes sheet-shaped `exports/…csv`, and prints the
main-channel “votes are in” announcement when the last required voter finishes.

```bash
# from repo root
python3 -m unittest tests.test_endgame_scoring tests.test_endgame_export -v
python3 scripts/run_endgame_vote_proof.py --out /tmp/endgame-vote-proof.txt
```

## CSV + live ceremony wiring proof

Same fixture close, then opens the shared DB with `CEREMONY_AUTO_SEED=0` and
asserts Discord votes/ranks survive (no fixture wipe) and the CSV has titles,
Average Weight, and per-voter raw scores.

```bash
python3 scripts/run_csv_live_ceremony_proof.py --out /tmp/csv-live-ceremony-proof.txt
```
