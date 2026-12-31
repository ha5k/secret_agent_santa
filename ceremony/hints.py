"""Ceremony hint helpers — cryptic clue + mission image.

Mirrors Discord hint_generator (two-word clue + Pollinations image).
Works offline via a local clue fallback and cached/fixture PNGs.
"""

from __future__ import annotations

import io
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

BASE = Path(__file__).resolve().parent
HINT_STATIC = BASE / "static" / "hints"
FIXTURE_HINTS = BASE / "fixtures" / "hints_2025.json"


def _local_cryptic_clue(task_text: str) -> str:
    """NLTK-free port of hint_generator.generate_cryptic_clue."""
    clean_text = re.sub(r"http\S+", "", task_text or "")
    ignore_list = {
        "you",
        "must",
        "have",
        "want",
        "need",
        "task",
        "mission",
        "participant",
        "sas",
        "year",
        "time",
        "day",
        "week",
        "secret",
        "agent",
        "asai",
        "bibler",
        "hardy",
        "hanifen",
        "santa",
        "peggy",
        "mom",
        "dad",
        "david",
        "kate",
        "kyle",
        "jenn",
        "tommy",
        "annie",
        "justin",
        "liz",
        "eamonn",
        "prior",
        "least",
        "while",
        "wearing",
        "with",
        "from",
        "that",
        "this",
        "your",
        "their",
        "each",
        "into",
        "onto",
        "about",
        "until",
        "create",
        "bring",
    }
    weak_verbs = {
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "do",
        "does",
        "did",
        "have",
        "has",
        "had",
    }
    tokens = [w for w in re.findall(r"[A-Za-z]+", clean_text) if len(w) > 1 and w.lower() != "ve"]
    if not tokens:
        return "OPERATION CLASSIFIED"

    verb = "OPERATION"
    for w in tokens:
        wl = w.lower()
        if wl in weak_verbs or wl in ignore_list:
            continue
        # Prefer action-y words (heuristic without POS tagger)
        if wl.endswith(("ing", "ate", "ize", "ise")) or wl in {
            "take",
            "plant",
            "wear",
            "order",
            "post",
            "watch",
            "steal",
            "leave",
            "whisper",
            "photobomb",
            "request",
            "bring",
            "create",
            "build",
            "play",
            "burgle",
        }:
            verb = w.upper()
            break
    else:
        for w in tokens:
            if w.lower() not in ignore_list and w.lower() not in weak_verbs:
                verb = w.upper()
                break

    generic_nouns = {"someone", "person", "thing", "one", "place", "everyone", "anyone", "photo", "picture"}
    noun = "CLASSIFIED"
    # Prefer capitalized mid-list tokens (proper-ish) then longer commons
    for w in tokens:
        if w[0].isupper() and w.lower() not in ignore_list and w.lower() not in generic_nouns:
            noun = w.upper()
            break
    if noun == "CLASSIFIED":
        commons = [
            w
            for w in tokens
            if w.lower() not in ignore_list
            and w.lower() not in generic_nouns
            and w.lower() not in weak_verbs
            and w.upper() != verb
        ]
        if commons:
            # Prefer later concrete nouns
            noun = max(commons, key=len).upper()

    return f"{verb} {noun}"


def generate_cryptic_clue(task_text: str) -> str:
    """Prefer upstream hint_generator when importable; else local port."""
    try:
        from hint_generator import generate_cryptic_clue as upstream  # type: ignore

        return upstream(task_text)
    except Exception:
        return _local_cryptic_clue(task_text)


def _fixture_clue(task_id: int) -> Optional[str]:
    if not FIXTURE_HINTS.exists():
        return None
    import json

    data = json.loads(FIXTURE_HINTS.read_text(encoding="utf-8"))
    entry = data.get(str(task_id)) or data.get(task_id)
    if isinstance(entry, dict):
        return entry.get("clue")
    return None


def clue_for_task(task_id: int, details: str, title: str = "") -> str:
    fixed = _fixture_clue(int(task_id))
    if fixed:
        return fixed
    text = details or title
    return generate_cryptic_clue(text)


def _write_placeholder_image(path: Path, title: str, clue: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1024, 1024), (8, 10, 8))
    draw = ImageDraw.Draw(img)
    # Atmosphere
    draw.ellipse((120, 80, 900, 700), fill=(18, 48, 28))
    draw.ellipse((280, 220, 740, 680), fill=(160, 24, 32))
    # Santa-ish circle head
    draw.ellipse((390, 260, 630, 500), fill=(245, 232, 220))
    draw.polygon([(360, 280), (510, 120), (660, 280)], fill=(200, 30, 36))
    draw.rectangle((430, 500, 590, 780), fill=(200, 30, 36))
    try:
        font_lg = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54)
        font_sm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 36)
    except Exception:
        font_lg = ImageFont.load_default()
        font_sm = font_lg
    draw.rectangle((40, 820, 984, 980), fill=(0, 0, 0))
    draw.text((60, 840), clue, fill=(255, 214, 90), font=font_lg)
    draw.text((60, 920), title[:48], fill=(180, 180, 180), font=font_sm)
    img.save(path, format="PNG")


def _fetch_pollinations(prompt: str, dest: Path) -> bool:
    api_key = os.getenv("POLLINATIONS_API_KEY", "").strip()
    if not api_key:
        return False
    encoded = urllib.parse.quote(
        "Generate a cartoonish image of Santa Claus doing the secret task below. "
        f"The secret task is:\n{prompt.strip(chr(34))}"
    )
    url = (
        f"https://gen.pollinations.ai/image/{encoded}"
        f"?width=1024&height=1024&nologo=true&model=zimage&key={urllib.parse.quote(api_key)}"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "sas-ceremony/1.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            if resp.status != 200:
                return False
            data = resp.read()
        if not data or len(data) < 500:
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        # API may return JPEG; normalize to PNG for the static cache path.
        if data[:3] == b"\xff\xd8\xff":
            from io import BytesIO
            from PIL import Image

            Image.open(BytesIO(data)).convert("RGB").save(dest, format="PNG")
        else:
            dest.write_bytes(data)
        return True
    except Exception as exc:
        print(f"Pollinations image fetch failed: {exc}")
        return False


def ensure_hint_image(task_id: int, title: str, details: str, clue: str) -> str:
    """Return a /static/hints/... URL, generating or caching the PNG as needed."""
    HINT_STATIC.mkdir(parents=True, exist_ok=True)
    filename = f"{int(task_id)}.png"
    dest = HINT_STATIC / filename
    fixture = BASE / "fixtures" / "hint_images" / filename
    api_key = os.getenv("POLLINATIONS_API_KEY", "").strip()

    if dest.exists() and dest.stat().st_size > 500:
        return f"/static/hints/{filename}"

    prompt = details or title
    # Prefer live generation when a key is configured; fixtures are offline fallback.
    if api_key and _fetch_pollinations(prompt, dest):
        return f"/static/hints/{filename}"

    if fixture.exists():
        dest.write_bytes(fixture.read_bytes())
        return f"/static/hints/{filename}"

    if _fetch_pollinations(prompt, dest):
        return f"/static/hints/{filename}"

    _write_placeholder_image(dest, title=title, clue=clue)
    return f"/static/hints/{filename}"


def build_hint_payload(task: dict) -> dict:
    task_id = int(task["task_id"])
    title = task.get("title") or ""
    details = task.get("details") or ""
    clue = clue_for_task(task_id, details, title)
    image_url = ensure_hint_image(task_id, title, details, clue)
    return {
        "task_id": task_id,
        "title": title,
        "clue": clue,
        "image_url": image_url,
        "difficulty_rank": task.get("difficulty_rank"),
        "display_points": task.get("display_points"),
    }
