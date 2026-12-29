# Secret Agent Santa — Ceremony UI

Projector-ready webpage for the year-end difficulty reveal (Phase A) and agent accomplishment board (Phase B).

Uses **FastAPI + Jinja2 + HTMX** and a local SQLite seed DB. Discord voting / live aggregation ship in later PRs; this app auto-seeds ~10 fake ranked tasks so you can iterate on design without the bot.

## Run on the projector laptop

From the **repository root**:

```bash
python3 -m pip install -r ceremony/requirements.txt
# optional: set a passphrase (default is sas-ceremony)
export CEREMONY_PASSWORD='sas-ceremony'
# binds 127.0.0.1:8765 by default
python3 -m ceremony.app
```

Or with uvicorn:

```bash
python3 -m uvicorn ceremony.app:app --host 127.0.0.1 --port 8765
```

Open **http://127.0.0.1:8765/** in Chrome (full screen / present mode).

1. Log in with `CEREMONY_PASSWORD` (default `sas-ceremony`).
2. **Phase A · Reveal** — least → most difficult, one task at a time; mark assignee yes/no; **Pause** / **Next**.
3. After the last task, continue to **Phase B · Agent board** — mark agent accomplished per task.

### Useful env vars

| Variable | Default | Meaning |
|----------|---------|---------|
| `CEREMONY_PASSWORD` | `sas-ceremony` | Facilitator login |
| `CEREMONY_HOST` | `127.0.0.1` | Bind address (local-only) |
| `CEREMONY_PORT` | `8765` | Port |
| `CEREMONY_DB` | `ceremony/ceremony_seed.db` | SQLite path |
| `CEREMONY_AUTO_SEED` | `1` | Reseed demo data on startup |

Reseed without restart: Lobby → **Reseed demo data**.

### Manual seed

```bash
python3 -m ceremony.seed
```
