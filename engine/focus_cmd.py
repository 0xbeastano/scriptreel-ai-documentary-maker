"""`focus` step: extract 3-5 focal points per image via Gemini vision and cache to images/focus.json."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import requests

from .common import REPO_ROOT, film_dir, load_dotenv_key, load_shots, resolve_image_path

GEMINI_API_BASE = "https://generativelanguage.googleapis.com"


def load_focus_map(slug: str, config: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Load cached focal points from videos/<slug>/images/focus.json."""
    path = film_dir(slug, config) / "images" / "focus.json"
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def _detect_focus_points(api_key: str, model_id: str, img_path: Path) -> list[dict[str, Any]]:
    ext = img_path.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")

    prompt = (
        "Identify 3 to 5 key visual points of interest in this 16:9 illustration for documentary "
        "camera reframing (Ken Burns push-in and pans). Return ONLY a JSON array of objects, each with: "
        '{"x": float 0.0-1.0 (left to right), "y": float 0.0-1.0 (top to bottom), "label": "2-3 word label"}.'
    )
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"inlineData": {"mimeType": mime, "data": b64}},
                    {"text": prompt},
                ],
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
        },
    }
    resp = requests.post(
        f"{GEMINI_API_BASE}/v1beta/models/{model_id}:generateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini API HTTP {resp.status_code}: {resp.text[:300]}")

    text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    items = json.loads(text)
    cleaned: list[dict[str, Any]] = []
    for it in items[:5]:
        x = max(0.12, min(0.88, float(it["x"])))
        y = max(0.12, min(0.88, float(it["y"])))
        lbl = str(it.get("label", "detail")).strip()[:40]
        cleaned.append({"x": round(x, 3), "y": round(y, 3), "label": lbl})
    return cleaned


def run_focus(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    redo_shot_id: str | None = None,
) -> int:
    focus_cfg = config.get("focus") or {}
    if not focus_cfg.get("enabled", True):
        print("Focus step disabled in config.yaml.")
        return 0

    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    focus_path = fdir / "images" / "focus.json"
    focus_map = load_focus_map(slug, config)

    # Gather unique existing image refs
    targets: list[tuple[str, Path]] = []
    seen: set[str] = set()
    for ch in data.get("chapters", []):
        if chapter_filter and not redo_shot_id and ch["id"] != chapter_filter:
            continue
        for shot in ch.get("shots", []):
            if redo_shot_id and shot["id"] != redo_shot_id:
                continue
            if shot.get("template") == "map":
                continue
            img_ref = shot.get("image")
            if not img_ref or img_ref in seen:
                continue
            img_path = resolve_image_path(slug, img_ref, config)
            if not img_path.exists():
                continue
            if img_ref in focus_map and not redo_shot_id:
                continue
            seen.add(img_ref)
            targets.append((img_ref, img_path))

    if not targets:
        print(f"All existing images in '{slug}' already have cached focus points in focus.json.")
        return 0

    api_key = load_dotenv_key("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: GEMINI_API_KEY not found in .env.")
        return 1

    model_id = str(focus_cfg.get("model", "gemini-2.5-flash"))
    print(f"Extracting focal points for {len(targets)} image(s) with {model_id}...")

    focus_path.parent.mkdir(parents=True, exist_ok=True)
    ok = 0
    for img_ref, img_path in targets:
        try:
            pts = _detect_focus_points(api_key, model_id, img_path)
            focus_map[img_ref] = pts
            focus_path.write_text(json.dumps(focus_map, indent=2) + "\n", encoding="utf-8")
            labels = ", ".join(p["label"] for p in pts)
            print(f"  [OK] {img_ref}: {labels}")
            ok += 1
        except Exception as exc:
            print(f"  [WARN] {img_ref}: failed ({exc})")

    print(f"Focus extraction complete ({ok}/{len(targets)}) -> {focus_path.relative_to(REPO_ROOT)}")
    return 0
