"""`storyboard` step: generate PNG + PDF contact sheets of key frames per chapter."""

from __future__ import annotations

import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .build_cmd import _default_durations, run_build
from .captions import align_script_to_whisper, get_script_chapter_bodies
from .common import (
    REPO_ROOT,
    film_dir,
    format_yt_timestamp,
    load_shots,
    probe_duration,
    resolve_tool_bin,
    run_hyperframes,
)
from .timing import TimedShot, compute_chapter_timings, load_whisper_words


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            Path("C:/Windows/Fonts/georgiab.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
            Path("/System/Library/Fonts/Supplemental/Georgia Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ]
        if bold
        else [
            Path("C:/Windows/Fonts/georgia.ttf"),
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("/System/Library/Fonts/Supplemental/Georgia.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ]
    )
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def _extract_frames_from_video(
    video_path: Path,
    timestamps: list[float],
    out_dir: Path,
    ffmpeg_bin: str,
) -> list[Path | None]:
    paths: list[Path | None] = []
    for idx, t in enumerate(timestamps):
        out_png = out_dir / f"frame-{idx:03d}.png"
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{max(0.0, t):.2f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_png),
            ],
            capture_output=True,
            text=True,
        )
        paths.append(out_png if res.returncode == 0 and out_png.exists() else None)
    return paths


def _extract_frames_from_snapshot(
    ch_dir: Path,
    timestamps: list[float],
    out_dir: Path,
    config: dict[str, Any],
) -> list[Path | None]:
    at_arg = ",".join(f"{max(0.0, t):.2f}" for t in timestamps)
    res = run_hyperframes(
        ["snapshot", str(ch_dir), "--at", at_arg, "--no-end", "--output", str(out_dir), "--json"],
        config,
        cwd=ch_dir,
        capture=True,
    )
    if res.returncode != 0:
        return [None] * len(timestamps)
    pngs = sorted(out_dir.glob("*.png"))
    if len(pngs) >= len(timestamps):
        return pngs[: len(timestamps)]
    return [pngs[i] if i < len(pngs) else None for i in range(len(timestamps))]


def _shot_caption_line(
    shot: dict[str, Any],
    start: float,
    end: float,
    aligned_words: list[dict[str, Any]],
) -> str:
    if aligned_words:
        in_shot = [w["display"] for w in aligned_words if w["end"] > start and w["start"] < end]
        if in_shot:
            snippet = " ".join(in_shot)
            return snippet[:96].rstrip() + ("..." if len(snippet) > 96 else "")
    fallback = str(shot.get("prompt") or shot.get("anchor") or shot.get("template") or "")
    return fallback[:96].rstrip() + ("..." if len(fallback) > 96 else "")


def _render_contact_sheet(
    film_title: str,
    ch_id: str,
    ch_title: str,
    cards: list[dict[str, Any]],
    total_dur: float,
    out_png: Path,
    cols: int,
    thumb_w: int,
    thumb_h: int,
) -> Path:
    pad = 36
    gap = 28
    header_h = 104
    card_footer_h = 112
    card_w = thumb_w
    card_h = thumb_h + card_footer_h
    rows = max(1, (len(cards) + cols - 1) // cols)

    canvas_w = pad * 2 + cols * card_w + (cols - 1) * gap
    canvas_h = header_h + pad + rows * card_h + (rows - 1) * gap + pad

    img = Image.new("RGB", (canvas_w, canvas_h), (239, 230, 211))  # warm parchment
    draw = ImageDraw.Draw(img)

    font_h1 = _load_font(34, bold=True)
    font_h2 = _load_font(20, bold=False)
    font_meta = _load_font(20, bold=True)
    font_cap = _load_font(18, bold=False)

    # Top header bar
    draw.rectangle([0, 0, canvas_w, header_h], fill=(46, 71, 86))
    draw.rectangle([0, header_h - 5, canvas_w, header_h], fill=(158, 74, 54))
    draw.text((pad, 20), f"{film_title}  ·  {ch_id.upper()}: {ch_title}", font=font_h1, fill=(247, 238, 215))
    draw.text(
        (pad, 64),
        f"Storyboard Contact Sheet  |  {len(cards)} shots  |  Total duration {format_yt_timestamp(total_dur)}",
        font=font_h2,
        fill=(232, 203, 155),
    )

    for idx, card in enumerate(cards):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (card_w + gap)
        y0 = header_h + pad + r * (card_h + gap)

        # Card shadow & container
        draw.rectangle([x0 + 4, y0 + 5, x0 + card_w + 4, y0 + card_h + 5], fill=(200, 188, 165))
        draw.rectangle([x0, y0, x0 + card_w, y0 + card_h], fill=(247, 238, 215), outline=(62, 50, 40), width=2)

        frame_path = card.get("frame_path")
        if frame_path and Path(frame_path).exists():
            with Image.open(frame_path) as fr:
                fr_rgb = fr.convert("RGB")
                fr_rgb.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
                paste_x = x0 + (thumb_w - fr_rgb.width) // 2
                paste_y = y0 + (thumb_h - fr_rgb.height) // 2
                draw.rectangle([x0, y0, x0 + thumb_w, y0 + thumb_h], fill=(32, 46, 56))
                img.paste(fr_rgb, (paste_x, paste_y))
        else:
            draw.rectangle([x0, y0, x0 + thumb_w, y0 + thumb_h], fill=(46, 71, 86))
            draw.text((x0 + 24, y0 + thumb_h // 2 - 12), f"{card['shot_id']} ({card['template']})", font=font_meta, fill=(247, 238, 215))

        # Metadata strip
        meta_y = y0 + thumb_h + 12
        draw.rectangle([x0, y0 + thumb_h, x0 + 8, y0 + card_h], fill=(158, 74, 54))
        draw.text(
            (x0 + 20, meta_y),
            f"{card['shot_id']}  ·  {card['template']}  ·  {card['time_range']}",
            font=font_meta,
            fill=(158, 74, 54),
        )
        wrapped_cap = textwrap.fill(card["caption"], width=58)
        cap_lines = wrapped_cap.splitlines()[:2]
        draw.multiline_text((x0 + 20, meta_y + 30), "\n".join(cap_lines), font=font_cap, fill=(62, 50, 40), spacing=4)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def run_storyboard(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
) -> int:
    sb_cfg = config.get("storyboard") or {}
    if not sb_cfg.get("enabled", True):
        print("Storyboard generation is disabled in config.yaml.")
        return 0

    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    sb_dir = fdir / "storyboards"
    sb_dir.mkdir(parents=True, exist_ok=True)

    cols = max(1, int(sb_cfg.get("columns", 2)))
    thumb_w = int(sb_cfg.get("thumb_width", 640))
    thumb_h = int(sb_cfg.get("thumb_height", 360))
    export_pdf = bool(sb_cfg.get("export_pdf", True))
    ffmpeg_bin = resolve_tool_bin("ffmpeg", config) or "ffmpeg"
    script_bodies = get_script_chapter_bodies(fdir / "script.md")
    film_title = slug.replace("-", " ").title()

    sheet_paths: list[Path] = []

    for idx, ch in enumerate(data.get("chapters", []), start=1):
        cid = ch["id"]
        if chapter_filter and cid != chapter_filter:
            continue

        wav = fdir / "audio" / f"{cid}.wav"
        jsn = fdir / "audio" / f"{cid}.json"
        shots = ch.get("shots", [])
        audio_dur = round(probe_duration(wav, config), 2) if wav.exists() else len(shots) * 10.0

        words: list[dict[str, Any]] = []
        if wav.exists() and jsn.exists():
            words = load_whisper_words(jsn)
            timed_shots: list[TimedShot] = compute_chapter_timings(shots, words, audio_dur)
        else:
            timed_shots = _default_durations(shots, audio_dur)

        aligned_words: list[dict[str, Any]] = []
        if words and script_bodies.get(cid):
            aligned_words = align_script_to_whisper(script_bodies[cid], words, time_offset=0.0)

        # Determine cold open offset if ch01 has one enabled
        co_cfg = (config.get("hooks") or {}).get("cold_open") or {}
        co_offset = 0.0
        if idx == 1 and co_cfg.get("enabled", False) and data.get("cold_open") != "off":
            co_obj = data.get("cold_open")
            if isinstance(co_obj, dict) and co_obj.get("image"):
                co_offset = float(co_obj.get("duration", co_cfg.get("duration", 4.0)))

        sample_times = [round(co_offset + ts.start + ts.duration * 0.45, 2) for ts in timed_shots]

        # Prefer rendered MP4 (fast), otherwise built HyperFrames composition snapshot
        mp4_cand = next(
            (
                p
                for p in (
                    fdir / "renders" / f"{cid}.mp4",
                    fdir / "renders" / f"{cid}-engine-draft.mp4",
                )
                if p.exists()
            ),
            None,
        )
        ch_dir = fdir / "chapters" / cid
        if mp4_cand is None and not (ch_dir / "index.html").exists():
            print(f"[{cid}] No render or build found — running build first...")
            rc = run_build(slug, config, chapter_filter=cid)
            if rc != 0:
                return rc

        with tempfile.TemporaryDirectory(prefix=f"sb-{cid}-", ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            if mp4_cand is not None:
                frames = _extract_frames_from_video(mp4_cand, sample_times, tmp_dir, ffmpeg_bin)
            else:
                frames = _extract_frames_from_snapshot(ch_dir, sample_times, tmp_dir, config)

            cards: list[dict[str, Any]] = []
            for ts, fpath in zip(timed_shots, frames):
                s = ts.shot
                t_range = f"{format_yt_timestamp(ts.start)} - {format_yt_timestamp(ts.end)}"
                cards.append(
                    {
                        "shot_id": s["id"],
                        "template": s.get("template", "zoom_in"),
                        "time_range": t_range,
                        "caption": _shot_caption_line(s, ts.start, ts.end, aligned_words),
                        "frame_path": fpath,
                    }
                )

            total_dur = timed_shots[-1].end if timed_shots else audio_dur
            out_png = sb_dir / f"{cid}-storyboard.png"
            _render_contact_sheet(
                film_title, cid, ch["title"], cards, total_dur, out_png, cols, thumb_w, thumb_h
            )
            sheet_paths.append(out_png)
            print(f"[{cid}] Storyboard PNG -> {out_png.relative_to(REPO_ROOT)}")

    if export_pdf and sheet_paths:
        pdf_path = sb_dir / "storyboard.pdf"
        pages = [Image.open(p).convert("RGB") for p in sheet_paths]
        try:
            pages[0].save(pdf_path, "PDF", resolution=150.0, save_all=True, append_images=pages[1:])
        finally:
            for pg in pages:
                pg.close()
        print(f"Storyboard PDF -> {pdf_path.relative_to(REPO_ROOT)}")

    return 0
