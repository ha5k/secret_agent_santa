# Secret Agent Santa — Ceremony UI

Projector-ready webpage for the year-end difficulty reveal (Phase A) and agent accomplishment board (Phase B).

Uses **FastAPI + Jinja2 + HTMX** and a local SQLite seed DB. By default it loads the **2025** chosen secret tasks and player names from `ceremony/fixtures/tasks_2025.json` (built from the historical scores sheet). The on-screen score is spreadsheet **Average Weight (column K)**, ranked least → most. Discord bot login is not required for the projector UI.

## Run on the projector laptop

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

Hints use the same machinery as Discord (`hint_generator.generate_cryptic_clue` + Pollinations image when `POLLINATIONS_API_KEY` is set). Offline, the app uses `ceremony/fixtures/hints_2025.json` clues and cached/placeholder PNGs under `ceremony/static/hints/`.

### Blank-slate live demo

By default the **2025** fixture copies sheet Yes/No into `assignee_accomplished` / `agent_accomplished`. For a rehearsal where you mark completions live, set **`CEREMONY_CLEAR_MARKS=1`**: same 2025 titles, players, and avg weights, but both mark columns seed as `NULL` (unset on the board).

### Useful env vars

| Variable | Default | Meaning |
|----------|---------|---------|
| `CEREMONY_PASSWORD` | `sas-ceremony` | Facilitator login |
| `CEREMONY_HOST` | `127.0.0.1` | Bind address (local-only) |
| `CEREMONY_PORT` | `8765` | Port |
| `CEREMONY_DB` | `ceremony/ceremony_seed.db` | SQLite path |
| `CEREMONY_AUTO_SEED` | `1` | Reseed on startup |
| `CEREMONY_SEED` | `2025` | `2025` (sheet fixture) or `demo` (placeholders) |
| `CEREMONY_CLEAR_MARKS` | `0` | `1` / `true` → seed accomplishments as unset (keep tasks/weights) |

Reseed without restart: Lobby → **Reseed demo data** (honors `CEREMONY_CLEAR_MARKS` if set when the process started).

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

**Note:** Running the Discord bot still needs `DISCORD_BOT_TOKEN`. The ceremony webpage alone is enough for a local 2025 projector rehearsal.
