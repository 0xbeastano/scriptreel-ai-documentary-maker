"""`draft`, `render`, and `shorts` steps."""

from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .captions import align_script_to_whisper, get_script_chapter_bodies, write_shorts_ass
from .common import (
    REPO_ROOT,
    film_dir,
    format_yt_timestamp,
    load_shots,
    parse_mm_ss,
    probe_duration,
    resolve_tool_bin,
    run_hyperframes,
)
from .timing import load_whisper_words


def _render_chapter(
    ch_dir: Path,
    out_mp4: Path,
    quality: str,
    fps: int,
    config: dict[str, Any],
) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    res = run_hyperframes(
        ["render", "--quality", quality, "--fps", str(fps), "--output", str(out_mp4)],
        config,
        cwd=ch_dir,
    )
    if res.returncode != 0:
        raise RuntimeError(f"HyperFrames render failed for {ch_dir.name} (exit {res.returncode})")


def run_draft(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    video_format: str = "landscape",
) -> int:
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    renders_dir = fdir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    is_vertical = video_format == "vertical"
    v_cfg = config.get("vertical") or {}
    fps = int(config["video"]["fps"])
    dw = int(v_cfg.get("draft_width", 720)) if is_vertical else int(config["video"].get("draft_width", 1280))
    dh = int(v_cfg.get("draft_height", 1280)) if is_vertical else int(config["video"].get("draft_height", 720))
    quality = str(config["video"].get("draft_quality", "draft"))
    ffmpeg_bin = resolve_tool_bin("ffmpeg", config) or "ffmpeg"

    for ch in data.get("chapters", []):
        cid = ch["id"]
        if chapter_filter and cid != chapter_filter:
            continue
        ch_dir = fdir / "chapters" / (f"{cid}-vertical" if is_vertical else cid)
        if not (ch_dir / "index.html").exists():
            raise FileNotFoundError(f"Built chapter missing ({ch_dir / 'index.html'}). Run 'build' first.")

        suffix = "-vertical" if is_vertical else ""
        tmp_full = renders_dir / f".{cid}{suffix}-draft-full.mp4"
        draft_mp4 = renders_dir / f"{cid}{suffix}-engine-draft.mp4"
        print(f"[{cid}] Rendering {'vertical ' if is_vertical else ''}draft ({quality}) -> {dw}x{dh}...")
        _render_chapter(ch_dir, tmp_full, quality, fps, config)

        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(tmp_full),
                "-vf",
                f"scale={dw}:{dh}:flags=lanczos",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                str(draft_mp4),
            ],
            check=True,
        )
        tmp_full.unlink(missing_ok=True)
        dur = probe_duration(draft_mp4, config)
        print(f"[{cid}] Draft ready ({dur:.2f}s): {draft_mp4.relative_to(REPO_ROOT)}")

    return 0


def concat_chapters_with_crossfade(
    chapter_files: list[tuple[str, str, Path]],
    final_mp4: Path,
    crossfade: float,
    config: dict[str, Any],
) -> None:
    """Concatenate chapter MP4s with `crossfade` second xfade/acrossfade and print YouTube chapters."""
    ffmpeg_bin = resolve_tool_bin("ffmpeg", config) or "ffmpeg"
    if len(chapter_files) == 1:
        _, title, mp4 = chapter_files[0]
        subprocess.run([ffmpeg_bin, "-y", "-i", str(mp4), "-c", "copy", str(final_mp4)], check=True)
        print("\n=== YOUTUBE CHAPTERS ===")
        print(f"00:00 {title}")
        return

    durations = [probe_duration(mp4, config) for _, _, mp4 in chapter_files]
    inputs: list[str] = []
    for _, _, mp4 in chapter_files:
        inputs.extend(["-i", str(mp4)])

    v_filters: list[str] = []
    a_filters: list[str] = []
    cum = durations[0]
    prev_v = "[0:v]"
    prev_a = "[0:a]"
    chapter_starts = [0.0]

    for i in range(1, len(chapter_files)):
        offset = max(0.0, round(cum - crossfade, 3))
        chapter_starts.append(offset)
        v_out = "[vout]" if i == len(chapter_files) - 1 else f"[v{i}]"
        a_out = "[aout]" if i == len(chapter_files) - 1 else f"[a{i}]"
        v_filters.append(f"{prev_v}[{i}:v]xfade=transition=fade:duration={crossfade}:offset={offset}{v_out}")
        a_filters.append(f"{prev_a}[{i}:a]acrossfade=d={crossfade}{a_out}")
        prev_v = v_out
        prev_a = a_out
        cum = offset + durations[i]

    filter_complex = ";".join(v_filters + a_filters)
    cmd = [
        ffmpeg_bin,
        "-y",
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(final_mp4),
    ]
    subprocess.run(cmd, check=True)

    print("\n=== YOUTUBE CHAPTERS ===")
    for (_, title, _), start_sec in zip(chapter_files, chapter_starts):
        print(f"{format_yt_timestamp(start_sec)} {title}")


def run_render(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    video_format: str = "landscape",
) -> int:
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    renders_dir = fdir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    is_vertical = video_format == "vertical"
    suffix = "-vertical" if is_vertical else ""
    fps = int(config["video"]["fps"])
    quality = str(config["video"].get("render_quality", "looks"))
    crossfade = float(config["video"].get("crossfade_length", 0.5))

    rendered_all: list[tuple[str, str, Path]] = []
    for ch in data.get("chapters", []):
        cid = ch["id"]
        out_mp4 = renders_dir / f"{cid}{suffix}.mp4"
        if not chapter_filter or cid == chapter_filter:
            ch_dir = fdir / "chapters" / f"{cid}{suffix}"
            if not (ch_dir / "index.html").exists():
                raise FileNotFoundError(f"Built chapter missing ({ch_dir / 'index.html'}). Run 'build' first.")
            res_label = "1080x1920" if is_vertical else "1080p"
            print(f"[{cid}] Rendering {res_label} ({quality}) -> {out_mp4.name}...")
            _render_chapter(ch_dir, out_mp4, quality, fps, config)
        if out_mp4.exists():
            rendered_all.append((cid, ch["title"], out_mp4))

    if not chapter_filter and len(rendered_all) == len(data.get("chapters", [])):
        final_mp4 = fdir / ("final-vertical.mp4" if is_vertical else "final.mp4")
        print(f"\nConcatenating {len(rendered_all)} chapters with {crossfade}s crossfades -> {final_mp4.name}...")
        concat_chapters_with_crossfade(rendered_all, final_mp4, crossfade, config)
        print(f"Final film ready: {final_mp4.relative_to(REPO_ROOT)}")

    return 0


def _load_hook_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        # Windows
        Path("C:/Windows/Fonts/georgiab.ttf"),
        Path("C:/Windows/Fonts/georgia.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
        # macOS
        Path("/System/Library/Fonts/Supplemental/Georgia Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Georgia.ttf"),
        Path("/Library/Fonts/Georgia Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        # Linux
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"),
        Path("/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def _render_hook_overlay(hook_text: str, out_png: Path) -> None:
    """Create a 1080x1920 transparent PNG with a cut-paper top hook card."""
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font = _load_hook_font(54)
    wrapped = textwrap.fill(hook_text.strip(), width=26)
    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=12, align="center")
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    pad_x, pad_y = 48, 36
    card_w = min(920, tw + pad_x * 2)
    card_h = th + pad_y * 2
    x0 = (w - card_w) // 2
    y0 = 180

    draw.rectangle([x0 + 8, y0 + 10, x0 + card_w + 8, y0 + card_h + 10], fill=(20, 16, 12, 130))
    draw.rectangle([x0, y0, x0 + card_w, y0 + card_h], fill=(247, 238, 215, 242), outline=(62, 50, 40, 255), width=3)
    draw.rectangle([x0, y0, x0 + 12, y0 + card_h], fill=(158, 74, 54, 255))

    tx = x0 + (card_w - tw) // 2
    ty = y0 + (card_h - th) // 2 - 4
    draw.multiline_text((tx, ty), wrapped, font=font, fill=(62, 50, 40, 255), spacing=12, align="center")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)


def _collect_global_words(slug: str, data: dict[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect script.md aligned words mapped onto the global final.mp4 timeline."""
    fdir = film_dir(slug, config)
    script_bodies = get_script_chapter_bodies(fdir / "script.md")
    crossfade = float(config["video"].get("crossfade_length", 0.5))
    co_cfg = (config.get("hooks") or {}).get("cold_open") or {}
    co_dur = float(co_cfg.get("duration", 4.0)) if co_cfg.get("enabled", False) else 0.0

    all_words: list[dict[str, Any]] = []
    cum = 0.0
    for idx, ch in enumerate(data.get("chapters", [])):
        cid = ch["id"]
        wav = fdir / "audio" / f"{cid}.wav"
        jsn = fdir / "audio" / f"{cid}.json"
        if not wav.exists() or not jsn.exists():
            continue
        dur = probe_duration(wav, config)
        ch_off = co_dur if idx == 0 else 0.0
        if script_bodies.get(cid):
            aligned = align_script_to_whisper(
                script_bodies[cid],
                load_whisper_words(jsn),
                time_offset=cum + ch_off,
            )
            all_words.extend(aligned)
        cum = max(0.0, cum + dur + ch_off - crossfade)
    return all_words


def run_shorts(slug: str, config: dict[str, Any]) -> int:
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    shorts = data.get("shorts") or []
    if not shorts:
        print(f"No 'shorts' entries found in {slug}/shots.json.")
        return 0

    src_video = fdir / "final.mp4"
    if not src_video.exists():
        ch01 = fdir / "renders" / "ch01.mp4"
        if ch01.exists():
            src_video = ch01
        else:
            raise FileNotFoundError(f"Source film missing: {fdir / 'final.mp4'}. Run 'render' first.")

    shorts_dir = fdir / "shorts"
    shorts_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = resolve_tool_bin("ffmpeg", config) or "ffmpeg"
    cap_cfg = config.get("captions") or {}
    global_words = _collect_global_words(slug, data, config)

    for idx, sh in enumerate(shorts[:3], start=1):
        start_s = parse_mm_ss(sh["start"])
        end_s = parse_mm_ss(sh["end"])
        dur_s = round(end_s - start_s, 3)
        hook = str(sh["hook"])

        hook_png = shorts_dir / f".hook-{idx:02d}.png"
        ass_path = shorts_dir / f".short-{idx:02d}.ass"
        out_mp4 = shorts_dir / f"short-{idx:02d}.mp4"
        _render_hook_overlay(hook, hook_png)

        clip_words = [w for w in global_words if w["end"] > start_s and w["start"] < end_s]
        use_ass = bool(clip_words and cap_cfg.get("burned_in", True))
        if use_ass:
            write_shorts_ass(
                clip_words,
                start_s,
                ass_path,
                words_per_cue=int(cap_cfg.get("shorts_words_per_cue", 2)),
            )

        print(f"[short-{idx:02d}] Cutting {sh['start']}..{sh['end']} ({dur_s:.1f}s) -> {out_mp4.name}")
        if use_ass:
            # Escape Windows path colons/backslashes for ffmpeg ass filter
            ass_esc = str(ass_path).replace("\\", "/").replace(":", r"\:")
            filter_complex = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:4,eq=brightness=-0.12[bgb];"
                "[fg]scale=1080:-2[fgs];"
                "[bgb][fgs]overlay=(W-w)/2:(H-h)/2-60[comp];"
                "[comp][1:v]overlay=0:0[with_hook];"
                f"[with_hook]ass='{ass_esc}'[v]"
            )
        else:
            filter_complex = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=28:4,eq=brightness=-0.12[bgb];"
                "[fg]scale=1080:-2[fgs];"
                "[bgb][fgs]overlay=(W-w)/2:(H-h)/2+110[comp];"
                "[comp][1:v]overlay=0:0[v]"
            )

        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                str(start_s),
                "-t",
                str(dur_s),
                "-i",
                str(src_video),
                "-i",
                str(hook_png),
                "-filter_complex",
                filter_complex,
                "-map",
                "[v]",
                "-map",
                "0:a",
                "-c:v",
                "libx264",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ],
            check=True,
        )
        hook_png.unlink(missing_ok=True)
        ass_path.unlink(missing_ok=True)
        print(f"[short-{idx:02d}] Ready: {out_mp4.relative_to(REPO_ROOT)}")

    return 0
