"""`cutout` step: run HyperFrames remove-background on shots marked template=='parallax'."""

from __future__ import annotations

from typing import Any

from .common import (
    film_dir,
    load_shots,
    resolve_cutout_path,
    resolve_image_path,
    run_hyperframes,
)


def run_cutout(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    redo: bool = False,
) -> int:
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    processed = 0
    skipped = 0

    for ch in data.get("chapters", []):
        if chapter_filter and ch["id"] != chapter_filter:
            continue
        for shot in ch.get("shots", []):
            if shot.get("template") != "parallax":
                continue
            sid = shot["id"]
            img_ref = shot.get("image")
            if not img_ref:
                continue
            src_path = resolve_image_path(slug, img_ref, config)
            if not src_path.exists():
                print(f"[{sid}] Source image missing, skipping cutout: {img_ref}")
                skipped += 1
                continue
            out_path = resolve_cutout_path(slug, sid, config)
            if out_path.exists() and not redo:
                print(f"[{sid}] Cutout exists, skipping: {out_path.name}")
                skipped += 1
                continue
            out_path.parent.mkdir(parents=True, exist_ok=True)
            print(f"[{sid}] Running remove-background -> {out_path.name}...")
            res = run_hyperframes(["remove-background", str(src_path), "-o", str(out_path)], config, cwd=fdir)
            if res.returncode != 0:
                print(f"[{sid}] ERROR: remove-background failed (exit {res.returncode})")
                return res.returncode
            processed += 1

    print(f"Cutout complete: {processed} generated, {skipped} skipped.")
    return 0
