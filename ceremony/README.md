# Secret Agent Santa — Ceremony UI

Projector-ready webpage for the year-end difficulty reveal (Phase A) and agent accomplishment board (Phase B).

Uses **FastAPI + Jinja2 + HTMX** and SQLite. By default it loads the **2025** chosen secret tasks and player names from `ceremony/fixtures/tasks_2025.json` (built from the historical scores sheet). The on-screen score is spreadsheet **Average Weight (column K)**, ranked least → most.

## Run on the projector laptop (fixture / rehearsal)

From the **repository root**:

```bash
python3 -m pip install -r ceremony/requirements.txt
cp ceremony/.env.example ceremony/.env   # then edit placeholders (never commit .env)
set -a && source ceremony/.env && set +a
python3 -m ceremony.app
```

Or export vars by hand / with uvicorn:

```bash
CEREMONY_CLEAR_MARKS=1 python3 -m uvicorn ceremony.app:app --host 127.0.0.1 --port 8765
```

See **`ceremony/.env.example`** for `CEREMONY_*`, `POLLINATIONS_API_KEY`, and optional `DISCORD_BOT_TOKEN` placeholders.

Open **http://127.0.0.1:8765/** in Chrome (full screen / present mode).

1. Log in with `CEREMONY_PASSWORD` (default `sas-ceremony`).
2. **Phase A · Difficulty board** — Family Feud-style grid (least → most). Click a panel for **hints first** (title + two-word clue + image), then **Clear hints · reveal task** for the full brief; mark assignee yes/no; **Pause** / **Next** / back to **Board**.
3. **Phase B · Agent board** — mark agent accomplished per task (assignee names shown here).
4. Lobby → **Download scores CSV** when an export exists (also at `exports/endgame_scores.csv`).

Hints use the same machinery as Discord (`hint_generator.generate_cryptic_clue` + Pollinations image when `POLLINATIONS_API_KEY` is set). Offline, the app uses `ceremony/fixtures/hints_2025.json` clues and cached/placeholder PNGs under `ceremony/static/hints/`.

### Blank-slate fixture demo

By default the **2025** fixture copies sheet Yes/No into `assignee_accomplished` / `agent_accomplished`. For a rehearsal where you mark completions live, set **`CEREMONY_CLEAR_MARKS=1`**: same 2025 titles, players, and avg weights, but both mark columns seed as `NULL` (unset on the board).

## Live wiring (same SQLite as the Discord bot)

After Discord voting closes (“Votes are in!”), ranks and Average Weight % live in the bot DB (`game_database.db` by default). Point the ceremony UI at that file and **disable auto-seed** so startup does not wipe votes:

```bash
# From the repository root (same machine / shared path as the bot DB)
export CEREMONY_DB="$(pwd)/game_database.db"   # or absolute path to the bot DB
export CEREMONY_AUTO_SEED=0
export CEREMONY_PASSWORD='sas-ceremony'
python3 -m pip install -r ceremony/requirements.txt
python3 -m ceremony.app
```

What this does:

| Setting | Effect |
|---------|--------|
| `CEREMONY_DB=…/game_database.db` | Ceremony reads/writes the same `endgame_tasks` / `ceremony_state` rows the bot scored |
| `CEREMONY_AUTO_SEED=0` | Startup only ensures schema exists — **never** deletes the DB or reseeds fixtures |
| Lobby **Reseed** | Disabled in live mode (403) so a click cannot unlink the shared DB |

Discord ranks appear on the Phase A board once `ceremony_state.phase` is `reveal_a` (set automatically when the last ballot closes). No fixture reseed required.

### Scores CSV (sheet-shaped)

When voting closes, the bot writes:

`exports/endgame_scores.csv`  
(override with `ENDGAME_CSV_PATH`)

Columns (historical sheet names where sensible):

- **Task Title**
- **Average Weight** (mean normalized × 100, same as UI `display_points`)
- **Points from {Voter}** — raw 1–100 scores per voter
- **Selector Completed** / **Agent Completed** (`assignee_accomplished` / `agent_accomplished`)

The CSV is refreshed when ceremony marks change. Download from Lobby → **Download scores CSV** (`GET /export/csv`) or open the file path above.

## Useful env vars

| Variable | Default | Meaning |
|----------|---------|---------|
| `CEREMONY_PASSWORD` | `sas-ceremony` | Facilitator login |
| `CEREMONY_HOST` | `127.0.0.1` | Bind address (local-only) |
| `CEREMONY_PORT` | `8765` | Port |
| `CEREMONY_DB` | `ceremony/ceremony_seed.db` | SQLite path — use `game_database.db` for live |
| `CEREMONY_AUTO_SEED` | `1` | `0` = live mode (no reseed / no DB wipe) |
| `CEREMONY_SEED` | `2025` | `2025` (sheet fixture) or `demo` (placeholders) |
| `CEREMONY_CLEAR_MARKS` | `0` | `1` / `true` → seed accomplishments as unset (fixture only) |
| `ENDGAME_CSV_PATH` | `exports/endgame_scores.csv` | Sheet-shaped scores export |

Reseed without restart (fixture mode only): Lobby → **Reseed demo data**.

### Rebuild the 2025 fixture from the Google Sheet

```bash
python3 ceremony/scripts/build_2025_fixture.py
# or from a local CSV export:
python3 ceremony/scripts/build_2025_fixture.py --csv /tmp/sas-tasks.csv
```

### Manual seed

```bash
CEREMONY_SEED=2025 python3 -m ceremony.seed
CEREMONY_SEED=2025 CEREMONY_CLEAR_MARKS=1 python3 -m ceremony.seed
```

**Note:** Running the Discord bot still needs `DISCORD_BOT_TOKEN`. The ceremony webpage alone is enough for a local 2025 projector rehearsal; live ranks need the shared bot DB + `CEREMONY_AUTO_SEED=0`.
