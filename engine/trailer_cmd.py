"""`trailer` step: build a <=40s 720p trailer MP4 (<9 MB) and looping highlight GIF (<8 MB)."""

from __future__ import annotations

import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .build_cmd import _default_durations, run_build
from .common import REPO_ROOT, film_dir, load_shots, probe_duration, resolve_tool_bin
from .render_cmd import run_draft
from .timing import compute_chapter_timings, load_whisper_words


def _pick_segments(
    slug: str,
    data: dict[str, Any],
    config: dict[str, Any],
    target_seconds: float,
) -> list[tuple[Path, float, float, str]]:
    """Select (mp4_path, start_s, dur_s, shot_id) segments prioritizing visual variety."""
    fdir = film_dir(slug, config)
    co_cfg = (config.get("hooks") or {}).get("cold_open") or {}
    segments: list[tuple[Path, float, float, str]] = []
    remaining = max(8.0, float(target_seconds))

    priority_order = {"parallax": 0, "map": 1, "quote_card": 2, "zoom_in": 3, "pan_right": 4, "pan_left": 5, "zoom_out": 6, "title_card": 7}

    for idx, ch in enumerate(data.get("chapters", []), start=1):
        cid = ch["id"]
        mp4 = next(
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
        if mp4 is None:
            continue
        mp4_dur = probe_duration(mp4, config)
        wav = fdir / "audio" / f"{cid}.wav"
        jsn = fdir / "audio" / f"{cid}.json"
        shots = ch.get("shots", [])
        if wav.exists() and jsn.exists():
            timed = compute_chapter_timings(shots, load_whisper_words(jsn), probe_duration(wav, config))
        else:
            timed = _default_durations(shots, mp4_dur)

        co_offset = 0.0
        if idx == 1 and co_cfg.get("enabled", False) and data.get("cold_open") != "off":
            co_obj = data.get("cold_open")
            if isinstance(co_obj, dict) and co_obj.get("image"):
                co_offset = float(co_obj.get("duration", co_cfg.get("duration", 4.0)))

        # First chapter: include cold open / opening shot (up to 6s)
        chosen_ids: set[str] = set()
        if idx == 1 and timed and remaining > 3.0:
            first = timed[0]
            seg_dur = min(remaining, max(3.5, min(6.5, co_offset + first.duration)))
            segments.append((mp4, 0.0, round(seg_dur, 2), first.shot["id"]))
            chosen_ids.add(first.shot["id"])
            remaining -= seg_dur

        # Pick strongest diverse shots from chapter
        ranked = sorted(
            timed,
            key=lambda ts: (priority_order.get(ts.shot.get("template", "zoom_in"), 9), ts.start),
        )
        for ts in ranked:
            if remaining < 3.2:
                break
            if ts.shot["id"] in chosen_ids:
                continue
            seg_start = round(co_offset + ts.start + 0.15, 2)
            seg_dur = round(min(remaining, max(3.5, min(6.5, ts.duration - 0.2))), 2)
            if seg_start + seg_dur > mp4_dur:
                seg_dur = round(max(1.5, mp4_dur - seg_start), 2)
            if seg_dur < 2.0:
                continue
            segments.append((mp4, seg_start, seg_dur, ts.shot["id"]))
            chosen_ids.add(ts.shot["id"])
            remaining -= seg_dur

    # Sort segments chronologically per source file
    segments.sort(key=lambda s: (str(s[0]), s[1]))
    return segments


def _encode_trailer_mp4(
    segments: list[tuple[Path, float, float, str]],
    out_mp4: Path,
    max_mb: float,
    ffmpeg_bin: str,
    config: dict[str, Any],
) -> float:
    """Concatenate segments with 0.35s crossfades into 720p MP4 capped under max_mb."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    fade_d = 0.35

    with tempfile.TemporaryDirectory(prefix="hf-trailer-", ignore_cleanup_errors=True) as tmp:
        tmp_dir = Path(tmp)
        clips: list[Path] = []
        durs: list[float] = []
        for idx, (src_mp4, st, dur, _) in enumerate(segments):
            clip_path = tmp_dir / f"seg-{idx:02d}.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{st:.2f}",
                    "-t",
                    f"{dur:.2f}",
                    "-i",
                    str(src_mp4),
                    "-vf",
                    "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-b:a",
                    "128k",
                    str(clip_path),
                ],
                check=True,
                capture_output=True,
            )
            clips.append(clip_path)
            durs.append(probe_duration(clip_path, config))

        est_total = max(1.0, sum(durs) - fade_d * max(0, len(clips) - 1))
        # Target 90% of max_mb to stay safely under cap
        max_bytes = max_mb * 1024 * 1024 * 0.90
        audio_kbps = 128
        video_kbps = max(450, min(2800, int((max_bytes * 8 / est_total) / 1000 - audio_kbps)))

        def _build_xfade(target_kbps: int) -> None:
            if len(clips) == 1:
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(clips[0]),
                        "-c:v",
                        "libx264",
                        "-b:v",
                        f"{target_kbps}k",
                        "-maxrate",
                        f"{int(target_kbps * 1.25)}k",
                        "-bufsize",
                        f"{target_kbps * 2}k",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac",
                        "-b:a",
                        f"{audio_kbps}k",
                        "-movflags",
                        "+faststart",
                        str(out_mp4),
                    ],
                    check=True,
                    capture_output=True,
                )
                return

            inputs: list[str] = []
            for cp in clips:
                inputs.extend(["-i", str(cp)])
            vf: list[str] = []
            af: list[str] = []
            cum = durs[0]
            pv, pa = "[0:v]", "[0:a]"
            for i in range(1, len(clips)):
                off = max(0.0, round(cum - fade_d, 3))
                vo = "[vout]" if i == len(clips) - 1 else f"[v{i}]"
                ao = "[aout]" if i == len(clips) - 1 else f"[a{i}]"
                vf.append(f"{pv}[{i}:v]xfade=transition=fade:duration={fade_d}:offset={off}{vo}")
                af.append(f"{pa}[{i}:a]acrossfade=d={fade_d}{ao}")
                pv, pa = vo, ao
                cum = off + durs[i]

            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    *inputs,
                    "-filter_complex",
                    ";".join(vf + af),
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "libx264",
                    "-b:v",
                    f"{target_kbps}k",
                    "-maxrate",
                    f"{int(target_kbps * 1.25)}k",
                    "-bufsize",
                    f"{target_kbps * 2}k",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    f"{audio_kbps}k",
                    "-movflags",
                    "+faststart",
                    str(out_mp4),
                ],
                check=True,
                capture_output=True,
            )

        _build_xfade(video_kbps)
        if out_mp4.stat().st_size > max_mb * 1024 * 1024:
            ratio = (max_mb * 1024 * 1024 * 0.85) / out_mp4.stat().st_size
            _build_xfade(max(320, int(video_kbps * ratio)))

    return probe_duration(out_mp4, config)


def export_looping_gif(
    src_mp4: Path,
    out_gif: Path,
    start_s: float = 0.0,
    duration_s: float = 9.0,
    max_mb: float = 8.0,
    ffmpeg_bin: str = "ffmpeg",
) -> float:
    """Create a looping highlight GIF under max_mb using FFmpeg 2-pass palettegen/paletteuse."""
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    presets = [
        (720, 14),
        (640, 12),
        (540, 10),
        (480, 9),
    ]
    with tempfile.TemporaryDirectory(prefix="hf-gif-", ignore_cleanup_errors=True) as tmp:
        pal = Path(tmp) / "palette.png"
        for width_px, fps in presets:
            vf_base = f"fps={fps},scale={width_px}:-1:flags=lanczos"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{max(0.0, start_s):.2f}",
                    "-t",
                    f"{max(1.0, duration_s):.2f}",
                    "-i",
                    str(src_mp4),
                    "-vf",
                    f"{vf_base},palettegen=stats_mode=diff",
                    str(pal),
                ],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{max(0.0, start_s):.2f}",
                    "-t",
                    f"{max(1.0, duration_s):.2f}",
                    "-i",
                    str(src_mp4),
                    "-i",
                    str(pal),
                    "-lavfi",
                    f"{vf_base}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                    "-loop",
                    "0",
                    str(out_gif),
                ],
                check=True,
                capture_output=True,
            )
            size_mb = out_gif.stat().st_size / (1024 * 1024)
            if size_mb <= max_mb:
                return size_mb
    return out_gif.stat().st_size / (1024 * 1024)


def run_trailer(
    slug: str,
    config: dict[str, Any],
    seconds: int | None = None,
    output_mp4: str | None = None,
    output_gif: str | None = None,
) -> int:
    tr_cfg = config.get("trailer") or {}
    if not tr_cfg.get("enabled", True):
        print("Trailer generation is disabled in config.yaml.")
        return 0

    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    target_sec = float(seconds or tr_cfg.get("default_seconds", 40))
    gif_sec = float(tr_cfg.get("gif_seconds", 9))
    max_mp4_mb = float(tr_cfg.get("max_mp4_mb", 9.0))
    max_gif_mb = float(tr_cfg.get("max_gif_mb", 8.0))
    ffmpeg_bin = resolve_tool_bin("ffmpeg", config) or "ffmpeg"

    # Ensure at least ch01 has a rendered MP4 or draft
    has_any_mp4 = any(
        (fdir / "renders" / f"{ch['id']}.mp4").exists()
        or (fdir / "renders" / f"{ch['id']}-engine-draft.mp4").exists()
        for ch in data.get("chapters", [])
    )
    if not has_any_mp4:
        print("No chapter renders found — building and drafting ch01 first...")
        rc = run_build(slug, config, chapter_filter="ch01")
        if rc != 0:
            return rc
        rc = run_draft(slug, config, chapter_filter="ch01")
        if rc != 0:
            return rc

    segments = _pick_segments(slug, data, config, target_sec)
    if not segments:
        print("ERROR: Could not select trailer segments.")
        return 1

    tr_dir = fdir / "trailer"
    mp4_path = Path(output_mp4) if output_mp4 else (tr_dir / "trailer.mp4")
    if not mp4_path.is_absolute():
        mp4_path = REPO_ROOT / mp4_path if output_mp4 else mp4_path
    gif_path = Path(output_gif) if output_gif else (tr_dir / "trailer.gif")
    if not gif_path.is_absolute():
        gif_path = REPO_ROOT / gif_path if output_gif else gif_path

    print(f"Building {target_sec:.0f}s trailer from {len(segments)} beat(s)...")
    tr_dur = _encode_trailer_mp4(segments, mp4_path, max_mp4_mb, ffmpeg_bin, config)
    mp4_mb = mp4_path.stat().st_size / (1024 * 1024)
    print(f"Trailer MP4 ({tr_dur:.2f}s, {mp4_mb:.2f} MB) -> {mp4_path}")

    # Pick highlight window near middle/map/parallax for looping GIF
    gif_start = max(0.0, round(min(tr_dur - gif_sec, tr_dur * 0.22), 2)) if tr_dur > gif_sec else 0.0
    gif_len = min(gif_sec, tr_dur)
    gif_mb = export_looping_gif(mp4_path, gif_path, start_s=gif_start, duration_s=gif_len, max_mb=max_gif_mb, ffmpeg_bin=ffmpeg_bin)
    print(f"Trailer GIF ({gif_len:.1f}s loop, {gif_mb:.2f} MB) -> {gif_path}")

    return 0
