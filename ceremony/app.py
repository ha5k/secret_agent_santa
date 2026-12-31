"""Secret Agent Santa — endgame ceremony projector UI.

Local-only FastAPI app. Bind 127.0.0.1 for the projector laptop.

Demo mode (default): auto-seeds fixture tasks into CEREMONY_DB.
Live mode: point CEREMONY_DB at the bot's game_database.db and set
CEREMONY_AUTO_SEED=0 so Discord ranks/votes are not wiped.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from ceremony.db import (
    connect,
    db_path,
    get_state,
    init_schema,
    mark_agent,
    mark_assignee,
    ranked_tasks,
    set_state,
    task_by_rank_index,
)
from ceremony.hints import build_hint_payload
from ceremony.seed import seed
from endgame_export import csv_path, write_endgame_csv

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
TEMPLATES = Jinja2Templates(directory=str(BASE_DIR / "templates"))

CEREMONY_PASSWORD = os.getenv("CEREMONY_PASSWORD", "sas-ceremony")
SESSION_SECRET = os.getenv("CEREMONY_SESSION_SECRET", secrets.token_hex(16))
AUTO_SEED = os.getenv("CEREMONY_AUTO_SEED", "1") != "0"
# Default seed profile is 2025 (real sheet fixture). Use CEREMONY_SEED=demo for placeholders.
CEREMONY_SEED = os.getenv("CEREMONY_SEED", "2025")
LIVE_DB = not AUTO_SEED


def _refresh_export_csv() -> Optional[Path]:
    """Rewrite sheet-shaped CSV after ceremony marks change (best-effort)."""
    try:
        return write_endgame_csv(db_file=db_path())
    except Exception as exc:  # pragma: no cover - UI should not crash on export
        print(f"endgame CSV refresh skipped: {exc}")
        return None


class NotAuthenticated(Exception):
    """Raised when the facilitator session is missing."""


app = FastAPI(title="SAS Ceremony", docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.exception_handler(NotAuthenticated)
async def not_authenticated_handler(request: Request, exc: NotAuthenticated):
    return RedirectResponse("/login", status_code=303)


@app.on_event("startup")
def on_startup() -> None:
    if AUTO_SEED:
        seed(reset=True, profile=CEREMONY_SEED)
    else:
        # Live wiring: open the shared bot DB; never delete/reseed it.
        init_schema()
        print(f"Ceremony live mode: CEREMONY_AUTO_SEED=0, DB={db_path()}")


def require_auth(request: Request) -> None:
    if not request.session.get("authed"):
        raise NotAuthenticated()


def render(request: Request, name: str, context: Optional[dict] = None, **kwargs):
    """Starlette 1.x TemplateResponse(request, name, context)."""
    ctx = dict(context or {})
    ctx.setdefault("request", request)
    return TEMPLATES.TemplateResponse(request, name, ctx, **kwargs)


def _ctx(request: Request, **extra):
    state = None
    tasks = []
    current = None
    total = 0
    conn = connect()
    try:
        state = get_state(conn)
        tasks = ranked_tasks(conn)
        total = len(tasks)
        idx = int(state.get("reveal_index") or 0)
        current = task_by_rank_index(conn, idx)
    finally:
        conn.close()

    export = csv_path()
    base = {
        "request": request,
        "brand": "Secret Agent Santa",
        "brand_short": "SAS",
        "state": state,
        "tasks": tasks,
        "current": current,
        "total": total,
        "index": int(state.get("reveal_index") or 0) if state else 0,
        "paused": bool(state and state.get("paused")),
        "phase": state.get("phase") if state else "reveal_a",
        "live_db": LIVE_DB,
        "db_path": str(db_path()),
        "csv_ready": export.is_file(),
        "csv_path": str(export.resolve()) if export.is_file() else str(export),
        "allow_reseed": AUTO_SEED,
    }
    base.update(extra)
    return base


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.session.get("authed"):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html", {"brand": "Secret Agent Santa", "error": None})


@app.post("/login")
async def login_submit(request: Request, password: str = Form(...)):
    if password != CEREMONY_PASSWORD:
        return render(
            request,
            "login.html",
            {
                "brand": "Secret Agent Santa",
                "error": "Wrong passphrase. Try again.",
            },
            status_code=401,
        )
    request.session["authed"] = True
    return RedirectResponse("/", status_code=303)


@app.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/", response_class=HTMLResponse)
async def lobby(request: Request):
    require_auth(request)
    return render(request, "lobby.html", _ctx(request))


@app.get("/reveal", response_class=HTMLResponse)
async def reveal_a(request: Request):
    """Phase A Family Feud-style difficulty board (dashboard)."""
    require_auth(request)
    ctx = _ctx(request)
    if ctx["phase"] == "reveal_b":
        return RedirectResponse("/agent", status_code=303)
    return render(request, "reveal_a.html", ctx)


def _select_task(conn, task_id: Optional[int] = None):
    """Set reveal_index from task_id when provided; return ranked tasks + state."""
    tasks = ranked_tasks(conn)
    if task_id is not None:
        idx = next((i for i, t in enumerate(tasks) if int(t["task_id"]) == int(task_id)), None)
        if idx is None:
            raise HTTPException(404, "Unknown task")
        set_state(conn, reveal_index=idx, paused=0, phase="reveal_a")
    return tasks, get_state(conn)


@app.get("/reveal/hints", response_class=HTMLResponse)
async def reveal_hints(request: Request, task_id: Optional[int] = None):
    """Hints-first screen: title, two-word clue, mission image."""
    require_auth(request)
    conn = connect()
    try:
        _tasks, state = _select_task(conn, task_id)
        if state.get("phase") == "reveal_b":
            return RedirectResponse("/agent", status_code=303)
    finally:
        conn.close()
    ctx = _ctx(request)
    if not ctx["current"]:
        return RedirectResponse("/reveal", status_code=303)
    ctx["hint"] = build_hint_payload(ctx["current"])
    return render(request, "reveal_hints.html", ctx)


@app.post("/reveal/hints/clear")
async def reveal_hints_clear(request: Request, task_id: Optional[int] = Form(None)):
    """Dismiss hints and open the full task reveal."""
    require_auth(request)
    conn = connect()
    try:
        _select_task(conn, task_id)
    finally:
        conn.close()
    return RedirectResponse("/reveal/detail", status_code=303)


@app.get("/reveal/detail", response_class=HTMLResponse)
async def reveal_detail(request: Request, task_id: Optional[int] = None):
    """Full reveal for one task (after clearing hints)."""
    require_auth(request)
    conn = connect()
    try:
        _tasks, state = _select_task(conn, task_id)
        if state.get("phase") == "reveal_b":
            return RedirectResponse("/agent", status_code=303)
    finally:
        conn.close()
    return render(request, "reveal_detail.html", _ctx(request))


@app.get("/reveal/partial", response_class=HTMLResponse)
async def reveal_partial(request: Request):
    """HTMX fragment for the current Phase A detail beat."""
    require_auth(request)
    return render(request, "partials/reveal_stage.html", _ctx(request))


@app.post("/reveal/pause")
async def reveal_pause(request: Request):
    require_auth(request)
    conn = connect()
    try:
        state = get_state(conn)
        set_state(conn, paused=0 if state.get("paused") else 1)
    finally:
        conn.close()
    if request.headers.get("HX-Request"):
        return render(request, "partials/reveal_stage.html", _ctx(request))
    return RedirectResponse("/reveal/detail", status_code=303)


@app.post("/reveal/next")
async def reveal_next(request: Request):
    require_auth(request)
    conn = connect()
    try:
        state = get_state(conn)
        tasks = ranked_tasks(conn)
        idx = int(state.get("reveal_index") or 0)
        if idx + 1 >= len(tasks):
            set_state(conn, phase="reveal_b", paused=0)
            if request.headers.get("HX-Request"):
                resp = Response(status_code=200)
                resp.headers["HX-Redirect"] = "/agent"
                return resp
            return RedirectResponse("/agent", status_code=303)
        set_state(conn, reveal_index=idx + 1, paused=0)
    finally:
        conn.close()
    # Next task starts on hints again
    if request.headers.get("HX-Request"):
        resp = Response(status_code=200)
        resp.headers["HX-Redirect"] = "/reveal/hints"
        return resp
    return RedirectResponse("/reveal/hints", status_code=303)


@app.post("/reveal/mark")
async def reveal_mark(request: Request, accomplished: int = Form(...)):
    require_auth(request)
    conn = connect()
    try:
        state = get_state(conn)
        task = task_by_rank_index(conn, int(state.get("reveal_index") or 0))
        if not task:
            raise HTTPException(404, "No current task")
        mark_assignee(conn, task["task_id"], 1 if accomplished else 0)
    finally:
        conn.close()
    _refresh_export_csv()
    if request.headers.get("HX-Request"):
        return render(request, "partials/reveal_stage.html", _ctx(request))
    return RedirectResponse("/reveal/detail", status_code=303)


@app.get("/agent", response_class=HTMLResponse)
async def agent_board(request: Request):
    require_auth(request)
    ctx = _ctx(request)
    return render(request, "reveal_b.html", ctx)


@app.post("/agent/mark")
async def agent_mark(
    request: Request,
    task_id: int = Form(...),
    accomplished: int = Form(...),
):
    require_auth(request)
    conn = connect()
    try:
        mark_agent(conn, task_id, 1 if accomplished else 0)
    finally:
        conn.close()
    _refresh_export_csv()
    if request.headers.get("HX-Request"):
        return render(request, "partials/agent_board.html", _ctx(request))
    return RedirectResponse("/agent", status_code=303)


@app.get("/export/csv")
async def download_csv(request: Request):
    """Download the sheet-shaped endgame scores CSV (auth required)."""
    require_auth(request)
    path = _refresh_export_csv() or csv_path()
    if not path.is_file():
        raise HTTPException(404, "CSV not ready yet — close Discord voting first.")
    return FileResponse(
        path,
        media_type="text/csv",
        filename=path.name,
    )


@app.post("/reset-seed")
async def reset_seed(request: Request):
    require_auth(request)
    if LIVE_DB:
        # Never unlink/wipe the shared bot DB in live mode.
        raise HTTPException(
            403,
            "Reseed disabled while CEREMONY_AUTO_SEED=0 (live DB). "
            "Unset live mode or use a separate seed DB.",
        )
    seed(reset=True, profile=CEREMONY_SEED)
    return RedirectResponse("/", status_code=303)


def main() -> None:
    import uvicorn

    host = os.getenv("CEREMONY_HOST", "127.0.0.1")
    port = int(os.getenv("CEREMONY_PORT", "8765"))
    uvicorn.run("ceremony.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
