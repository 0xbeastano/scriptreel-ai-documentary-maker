"""ScriptReel CLI: `python engine/run.py <step> [--film <slug>]`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running directly as `python engine/run.py ...` from repo root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.build_cmd import run_build
from engine.check_cmd import run_check
from engine.common import load_config
from engine.cutout_cmd import run_cutout
from engine.demo_cmd import run_demo
from engine.doctor_cmd import run_doctor
from engine.focus_cmd import run_focus
from engine.images_cmd import run_images
from engine.init_cmd import run_init
from engine.render_cmd import run_draft, run_render, run_shorts
from engine.storyboard_cmd import run_storyboard
from engine.trailer_cmd import run_trailer
from engine.voice_cmd import run_voice


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python engine/run.py",
        description="ScriptReel: Turn a script into a finished documentary, YouTube Short or Reel, with no editing software.",
    )
    parser.add_argument(
        "step",
        choices=[
            "doctor",
            "init",
            "demo",
            "check",
            "images",
            "focus",
            "voice",
            "cutout",
            "build",
            "draft",
            "render",
            "shorts",
            "storyboard",
            "trailer",
            "all",
        ],
        help="Pipeline step to run.",
    )
    parser.add_argument("--film", default=None, help="Film slug under videos/<slug>/ (required except for doctor/demo)")
    parser.add_argument("--chapter", default=None, help="Optional single chapter id (e.g. ch01)")
    parser.add_argument(
        "--format",
        dest="video_format",
        choices=["landscape", "vertical"],
        default="landscape",
        help="Output aspect ratio for build/draft/render (landscape 1920x1080 or vertical 1080x1920)",
    )
    parser.add_argument("--seconds", type=int, default=None, help="Target trailer length in seconds (default 40)")
    parser.add_argument("--output", default=None, help="Optional output path for trailer MP4")
    parser.add_argument("--gif-output", default=None, help="Optional output path for trailer GIF")
    parser.add_argument("--redo", default=None, help="Redo a specific shot id (images/focus) or force redo")
    parser.add_argument("--batch", action="store_true", help="Use Gemini Batch API for lower image cost")
    parser.add_argument("--yes", "-y", action="store_true", help="Skip interactive confirmation prompt")
    parser.add_argument("--force", action="store_true", help="Overwrite existing starter files on init")
    parser.add_argument("--config", default=None, help="Optional alternate config.yaml path")

    args = parser.parse_args(argv)
    config = load_config(Path(args.config) if args.config else None)
    step = args.step

    if step == "doctor":
        return run_doctor(config)
    if step == "demo":
        return run_demo(config, use_batch=args.batch, auto_yes=args.yes)

    if not args.film:
        parser.error(f"--film <slug> is required for '{step}'")
    slug = args.film

    if step == "init":
        return run_init(slug, config, force=args.force)
    if step == "check":
        return run_check(slug, config, chapter_filter=args.chapter)
    if step == "images":
        return run_images(
            slug,
            config,
            chapter_filter=args.chapter,
            redo_shot_id=args.redo,
            use_batch=args.batch,
            auto_yes=args.yes,
        )
    if step == "focus":
        return run_focus(slug, config, chapter_filter=args.chapter, redo_shot_id=args.redo)
    if step == "voice":
        return run_voice(slug, config, chapter_filter=args.chapter, redo=bool(args.redo))
    if step == "cutout":
        return run_cutout(slug, config, chapter_filter=args.chapter, redo=bool(args.redo))
    if step == "build":
        return run_build(slug, config, chapter_filter=args.chapter, video_format=args.video_format)
    if step == "draft":
        return run_draft(slug, config, chapter_filter=args.chapter, video_format=args.video_format)
    if step == "render":
        return run_render(slug, config, chapter_filter=args.chapter, video_format=args.video_format)
    if step == "shorts":
        return run_shorts(slug, config)
    if step == "storyboard":
        return run_storyboard(slug, config, chapter_filter=args.chapter)
    if step == "trailer":
        return run_trailer(
            slug,
            config,
            seconds=args.seconds,
            output_mp4=args.output,
            output_gif=args.gif_output,
        )
    if step == "all":
        for fn in (
            lambda: run_check(slug, config, chapter_filter=args.chapter),
            lambda: run_images(slug, config, chapter_filter=args.chapter, use_batch=args.batch, auto_yes=args.yes),
            lambda: run_focus(slug, config, chapter_filter=args.chapter),
            lambda: run_voice(slug, config, chapter_filter=args.chapter),
            lambda: run_cutout(slug, config, chapter_filter=args.chapter),
            lambda: run_build(slug, config, chapter_filter=args.chapter, video_format=args.video_format),
            lambda: run_render(slug, config, chapter_filter=args.chapter, video_format=args.video_format),
        ):
            rc = fn()
            if rc != 0:
                return rc
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
