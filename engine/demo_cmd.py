"""`demo` step: copy examples/demo-film into videos/demo-film and build + draft end-to-end."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .build_cmd import run_build
from .check_cmd import run_check
from .common import REPO_ROOT, film_dir, load_dotenv_key
from .cutout_cmd import run_cutout
from .focus_cmd import run_focus
from .images_cmd import run_images
from .render_cmd import run_draft
from .voice_cmd import run_voice


def run_demo(
    config: dict[str, Any],
    use_batch: bool = False,
    auto_yes: bool = False,
) -> int:
    slug = "demo-film"
    src_dir = REPO_ROOT / "examples" / "demo-film"
    if not src_dir.exists():
        print(f"ERROR: Demo film source not found: {src_dir}")
        return 1

    dst_dir = film_dir(slug, config)
    dst_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("script.md", "sources.md", "shots.json"):
        src = src_dir / fname
        dst = dst_dir / fname
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)

    print(f"=== DEMO FILM ({dst_dir.relative_to(REPO_ROOT)}) ===")

    api_key = load_dotenv_key("GEMINI_API_KEY")
    has_key = bool(api_key and len(api_key) >= 20 and "your_" not in api_key.lower())

    if has_key:
        print("\n[1/6] Generating missing demo images via Gemini...")
        rc = run_images(slug, config, use_batch=use_batch, auto_yes=auto_yes)
        if rc != 0:
            return rc
        print("\n[2/6] Extracting focal points...")
        run_focus(slug, config)
        print("\n[3/6] Creating parallax cutouts...")
        run_cutout(slug, config)
    else:
        print(
            "\n[1/6] GEMINI_API_KEY not set in .env — skipping AI image generation.\n"
            "      Demo will render animated cut-paper placeholder cards for image shots\n"
            "      alongside the live Natural Earth map animation and quote card."
        )

    print("\n[4/6] Generating narration (Kokoro) & word timings (Whisper)...")
    rc = run_voice(slug, config)
    if rc != 0:
        return rc

    print("\n[5/6] Validating anchors and schema...")
    rc = run_check(slug, config)
    if rc != 0:
        return rc

    print("\n[6/6] Building HyperFrames composition and rendering 720p draft...")
    rc = run_build(slug, config)
    if rc != 0:
        return rc

    rc = run_draft(slug, config)
    if rc != 0:
        return rc

    draft_path = dst_dir / "renders" / "ch01-engine-draft.mp4"
    print(f"\nDemo complete! Watch your draft at: {draft_path.relative_to(REPO_ROOT)}")
    return 0
