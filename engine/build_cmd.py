"""`build` step: generate HyperFrames chapter HTML from templates (beats, transitions, hooks, captions, audio)."""

from __future__ import annotations

import html as html_lib
import json
import shutil
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from .beats import plan_shot_beats, select_ambient_layer
from .captions import (
    align_script_to_whisper,
    build_caption_groups,
    build_vertical_caption_groups,
    export_film_srt,
    get_script_chapter_bodies,
)
from .common import (
    REPO_ROOT,
    VALID_TEMPLATES,
    film_dir,
    load_shots,
    probe_duration,
    resolve_cutout_path,
    resolve_image_path,
    roman_numeral,
    run_hyperframes,
)
from .focus_cmd import load_focus_map
from .map_math import build_map_context
from .timing import TimedShot, compute_chapter_timings, load_whisper_words


def _default_durations(shots: list[dict[str, Any]], audio_duration: float) -> list[TimedShot]:
    from .timing import AnchorMatch

    n = max(1, len(shots))
    step = round(max(6.0, audio_duration / n), 2)
    out: list[TimedShot] = []
    cur = 0.0
    for s in shots:
        dur = round(s.get("duration") or step, 2)
        end = round(cur + dur, 2)
        out.append(
            TimedShot(
                shot=s,
                start=round(cur, 2),
                end=end,
                duration=dur,
                match=AnchorMatch(s["id"], s.get("anchor", ""), False, round(cur, 2), 0.0, ""),
            )
        )
        cur = end
    return out


def _overlay_context(
    shot: dict[str, Any],
    shot_index: int,
    chapter_num: int,
    chapter_title: str,
    duration: float,
    config: dict[str, Any],
    captions_enabled: bool,
) -> dict[str, Any]:
    ov = shot.get("overlay") or {}
    tmpl = shot.get("template")
    title_len = float(config["video"].get("title_card_length", 4.0))
    auto_title = bool(config["video"].get("auto_chapter_title_overlay", True))

    show_chapter_title = bool(
        ov.get("chapter_title")
        or (shot_index == 0 and auto_title and tmpl != "title_card")
    )
    ch_label = ov.get("chapter_number") or f"Chapter {roman_numeral(chapter_num)}"
    ch_title = ov.get("chapter_title") or chapter_title

    title_start = 0.2
    title_dur = round(min(title_len, max(1.2, duration - 0.35)), 2)
    title_in = 0.25
    title_out = round(max(0.8, title_start + title_dur - 0.4), 2)

    label_txt = ov.get("label") or ""
    date_txt = ov.get("date") or ""
    sub_txt = ov.get("sublabel") or ""

    if label_txt and date_txt and date_txt not in label_txt:
        badge_title = f"{label_txt} · {date_txt}"
        badge_sub = sub_txt
    elif label_txt:
        badge_title = label_txt
        badge_sub = sub_txt or date_txt
    elif date_txt:
        badge_title = date_txt
        badge_sub = sub_txt
    else:
        badge_title = ""
        badge_sub = ""

    show_badge = bool(badge_title and tmpl not in ("map", "title_card"))
    badge_track = 5 if show_chapter_title else 4
    if ov.get("at") is not None:
        b_start = round(max(0.2, min(float(ov["at"]), max(0.2, duration - 1.2))), 2)
    elif show_chapter_title:
        b_start = round(min(max(0.5, title_start + title_dur + 0.2), max(0.5, duration - 1.5)), 2)
    else:
        b_start = round(min(1.4, max(0.3, duration * 0.25)), 2)
    b_dur = round(max(1.0, duration - b_start), 2)
    badge_in = round(b_start + 0.15, 2)
    badge_fade_out = bool(ov.get("fade_out", False))
    badge_out = round(b_start + b_dur - 0.45, 2)

    quote_txt = ov.get("quote") or ""
    quote_attr = ov.get("attribution") or ""
    show_quote_overlay = bool(quote_txt and tmpl != "quote_card")
    q_start = round(min(1.0, max(0.2, duration * 0.1)), 2)
    q_dur = round(max(1.5, duration - q_start - 0.2), 2)

    # Safe zone: move place/date labels to TOP area when burned-in captions use bottom 15%
    if ov.get("position"):
        badge_pos = ov["position"]
    elif captions_enabled:
        badge_pos = "top_right" if (show_chapter_title or shot_index % 2 == 1) else "top_left"
    else:
        badge_pos = "bottom_right" if (shot_index % 2 == 1) else "bottom_left"

    return {
        "show_chapter_title": show_chapter_title,
        "chapter_label": ch_label,
        "chapter_title": ch_title,
        "title_start": title_start,
        "title_dur": title_dur,
        "title_in": title_in,
        "title_out": title_out,
        "show_badge": show_badge,
        "badge_title": badge_title,
        "badge_sub": badge_sub,
        "badge_pos": badge_pos,
        "badge_start": b_start,
        "badge_dur": b_dur,
        "badge_track": badge_track,
        "badge_in": badge_in,
        "badge_fade_out": badge_fade_out,
        "badge_out": badge_out,
        "show_quote_overlay": show_quote_overlay,
        "quote_text": quote_txt,
        "quote_attr": quote_attr,
        "quote_start": q_start,
        "quote_dur": q_dur,
        "quote_track": 5 if show_chapter_title else 4,
        "quote_in": round(q_start + 0.2, 2),
        "quote_fade_out": q_dur > 3.5,
        "quote_out": round(q_start + q_dur - 0.45, 2),
        "card_eyebrow": ch_label,
        "card_title": ov.get("title") or ch_title,
        "card_sub": ov.get("date") or ov.get("sublabel") or "",
        "panel_duration": round(max(1.0, duration - 0.15), 2),
        "quote_card_duration": round(max(1.0, duration - 0.25), 2),
        "map_badge_title": badge_title,
        "map_badge_sub": badge_sub,
    }


def _copy_if_different(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size == src.stat().st_size and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    shutil.copy2(src, dst)


def _db_to_gain(db: float) -> float:
    return round(10.0 ** (db / 20.0), 4)


def _build_music_automation(
    words: list[dict[str, Any]],
    total_dur: float,
    time_offset: float,
    music_db: float,
    pause_db: float,
) -> str:
    """Build Web Audio ducking volume envelope (<=512 points) as HTML-escaped JSON."""
    speech_gain = _db_to_gain(music_db)
    pause_gain = _db_to_gain(pause_db)
    points: list[dict[str, Any]] = [{"t": 0.0, "v": pause_gain}]

    if words:
        first_s = max(0.2, round(words[0]["start"] + time_offset, 2))
        if first_s > 0.3:
            points.append({"t": round(first_s - 0.2, 2), "v": pause_gain})
        points.append({"t": first_s, "v": speech_gain})

        for i in range(len(words) - 1):
            gap = words[i + 1]["start"] - words[i]["end"]
            if gap >= 0.7 and len(points) < 490:
                t_up = round(words[i]["end"] + time_offset + 0.1, 2)
                t_dn = round(words[i + 1]["start"] + time_offset - 0.1, 2)
                if t_dn > t_up + 0.2:
                    points.append({"t": t_up, "v": speech_gain})
                    points.append({"t": round(t_up + 0.2, 2), "v": pause_gain})
                    points.append({"t": round(t_dn - 0.2, 2), "v": pause_gain})
                    points.append({"t": t_dn, "v": speech_gain})

        last_e = round(words[-1]["end"] + time_offset + 0.15, 2)
        if last_e < total_dur - 0.2:
            points.append({"t": last_e, "v": speech_gain})
            points.append({"t": round(min(total_dur, last_e + 0.4), 2), "v": pause_gain})

    payload = {"version": 1, "lanes": [{"target": "volume", "points": points[:510]}]}
    return html_lib.escape(json.dumps(payload, separators=(",", ":")), quote=True)


def _find_music_file(slug: str, ch: dict[str, Any], data: dict[str, Any], config: dict[str, Any]) -> Path | None:
    mix_cfg = config.get("audio_mix") or {}
    if not mix_cfg.get("enabled", False):
        return None
    music_dir = REPO_ROOT / str(mix_cfg.get("music_dir", "audio-library/music"))
    if not music_dir.exists():
        return None
    explicit = ch.get("music") or data.get("music")
    if explicit:
        p = music_dir / str(explicit)
        return p if p.exists() else None
    for ext in ("*.mp3", "*.wav", "*.m4a", "*.ogg"):
        found = sorted(music_dir.glob(ext))
        if found:
            return found[0]
    return None


def _pick_cold_open_shot(slug: str, data: dict[str, Any], config: dict[str, Any]) -> dict[str, Any] | None:
    co_cfg = (config.get("hooks") or {}).get("cold_open") or {}
    if not co_cfg.get("enabled", False):
        return None
    co_json = data.get("cold_open")
    if co_json == "off":
        return None
    if isinstance(co_json, dict) and co_json.get("image"):
        img_p = resolve_image_path(slug, co_json["image"], config)
        if img_p.exists():
            return {
                "image": co_json["image"],
                "duration": float(co_json.get("duration", co_cfg.get("duration", 4.0))),
                "text": co_json.get("text", ""),
                "shot_id": co_json.get("shot_id", "ch01-s01"),
            }
    # Auto-pick the most dramatic parallax shot in ch01 whose image exists
    ch01_shots = (data.get("chapters") or [{}])[0].get("shots") or []
    for s in ch01_shots:
        if s.get("template") == "parallax" and s.get("image"):
            if resolve_image_path(slug, s["image"], config).exists():
                return {
                    "image": s["image"],
                    "duration": float(co_cfg.get("duration", 4.0)),
                    "text": "",
                    "shot_id": s["id"],
                }
    return None


def _pick_next_chapter_teaser(
    slug: str,
    next_ch: dict[str, Any] | None,
    last_shot_dur: float,
    config: dict[str, Any],
) -> dict[str, Any]:
    t_cfg = (config.get("hooks") or {}).get("chapter_teasers") or {}
    if not t_cfg.get("enabled", False) or not next_ch or last_shot_dur < 5.0:
        return {"enabled": False}

    flash_sec = float(t_cfg.get("flash_seconds", 1.5))
    win_sec = float(t_cfg.get("window_seconds", 3.0))
    # Pick strongest shot in next chapter with an existing image
    chosen_img = None
    for s in next_ch.get("shots", []):
        if s.get("template") == "parallax" and s.get("image"):
            p = resolve_image_path(slug, s["image"], config)
            if p.exists():
                chosen_img = p
                break
    if not chosen_img:
        for s in next_ch.get("shots", []):
            if s.get("image"):
                p = resolve_image_path(slug, s["image"], config)
                if p.exists():
                    chosen_img = p
                    break
    if not chosen_img:
        return {"enabled": False}

    start_t = round(max(0.5, last_shot_dur - min(win_sec, flash_sec + 0.6)), 2)
    return {
        "enabled": True,
        "src_path": chosen_img,
        "image_src": f"assets/images/{chosen_img.name}",
        "title": next_ch["title"],
        "start": start_t,
        "duration": round(min(flash_sec, last_shot_dur - start_t - 0.15), 2),
    }


def build_chapter(
    slug: str,
    data: dict[str, Any],
    ch: dict[str, Any],
    next_ch: dict[str, Any] | None,
    chapter_num: int,
    script_body: str,
    focus_map: dict[str, list[dict[str, Any]]],
    config: dict[str, Any],
    env: Environment,
    video_format: str = "landscape",
) -> tuple[bool, Path, list[dict[str, Any]], float]:
    fdir = film_dir(slug, config)
    cid_ch = ch["id"]
    is_vertical = video_format == "vertical"
    ch_dir = fdir / "chapters" / (f"{cid_ch}-vertical" if is_vertical else cid_ch)
    comp_dir = ch_dir / "compositions"
    assets_img_dir = ch_dir / "assets" / "images"
    assets_audio_dir = ch_dir / "assets" / "audio"
    assets_maps_dir = ch_dir / "assets" / "maps"
    assets_sfx_dir = ch_dir / "assets" / "sfx"

    comp_dir.mkdir(parents=True, exist_ok=True)
    assets_img_dir.mkdir(parents=True, exist_ok=True)
    assets_audio_dir.mkdir(parents=True, exist_ok=True)

    hf_json = {
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
        "media": {"autoProxy": True},
    }
    (ch_dir / "hyperframes.json").write_text(json.dumps(hf_json, indent=2), encoding="utf-8")

    wav_src = fdir / "audio" / f"{cid_ch}.wav"
    json_src = fdir / "audio" / f"{cid_ch}.json"
    audio_src_rel = ""
    audio_dur = 0.0
    words: list[dict[str, Any]] = []
    shots = ch.get("shots", [])

    if wav_src.exists():
        _copy_if_different(wav_src, assets_audio_dir / wav_src.name)
        audio_src_rel = f"assets/audio/{wav_src.name}"
        audio_dur = round(probe_duration(wav_src, config), 2)

    if wav_src.exists() and json_src.exists():
        words = load_whisper_words(json_src)
        timed_shots = compute_chapter_timings(shots, words, audio_dur)
    else:
        print(f"[{cid_ch}] WARNING: missing audio/transcript; using fallback shot durations.")
        timed_shots = _default_durations(shots, audio_dur or len(shots) * 10.0)

    v_cfg = config.get("vertical") or {}
    width = int(v_cfg.get("width", 1080)) if is_vertical else int(config["video"]["width"])
    height = int(v_cfg.get("height", 1920)) if is_vertical else int(config["video"]["height"])
    fps = int(config["video"]["fps"])

    cap_cfg = config.get("captions") or {}
    captions_burned_in = bool(cap_cfg.get("burned_in", False))
    trans_cfg = config.get("transitions") or {}
    trans_enabled = bool(trans_cfg.get("enabled", False))
    trans_dur = float(trans_cfg.get("duration", 0.5))
    trans_styles = list(trans_cfg.get("styles") or ["paper_slide", "torn_reveal", "layer_wipe"])

    # Cold open (Chapter 1 only)
    cold_open_ctx = None
    cold_offset = 0.0
    if chapter_num == 1:
        co = _pick_cold_open_shot(slug, data, config)
        if co:
            co_dur = round(co["duration"], 2)
            co_src = resolve_image_path(slug, co["image"], config)
            _copy_if_different(co_src, assets_img_dir / co_src.name)
            co_cutout = resolve_cutout_path(slug, co["shot_id"], config)
            co_fg_rel = ""
            if co_cutout.exists():
                _copy_if_different(co_cutout, assets_img_dir / co_cutout.name)
                co_fg_rel = f"assets/images/{co_cutout.name}"
            s00_html = env.get_template("cold_open.html").render(
                cid="s00",
                width=width,
                height=height,
                is_vertical=is_vertical,
                duration=co_dur,
                anim_duration=round(max(0.4, co_dur - 0.08), 2),
                image_src=f"assets/images/{co_src.name}",
                fg_cutout_src=co_fg_rel,
                alt_text="Cold open preview",
                hook_text=co["text"],
                fonts=config["fonts"],
            )
            (comp_dir / "s00.html").write_text(s00_html, encoding="utf-8")
            cold_open_ctx = {"duration": co_dur}
            cold_offset = co_dur

    index_shots: list[dict[str, Any]] = []
    sfx_tracks: list[dict[str, Any]] = []
    prev_image_rel = ""

    for idx, ts in enumerate(timed_shots):
        shot = ts.shot
        sid = shot["id"]
        comp_id = f"s{idx + 1:02d}"
        tmpl_name = str(shot.get("template", "zoom_in"))
        if tmpl_name not in VALID_TEMPLATES:
            raise ValueError(f"{sid}: unknown template '{tmpl_name}'")

        if not ts.match.found and json_src.exists():
            print(f"[{cid_ch}] WARNING {sid}: anchor '{shot.get('anchor')}' not found (best={ts.match.confidence})")

        duration = ts.duration
        anim_duration = round(max(0.4, duration - 0.08), 2)

        ctx: dict[str, Any] = {
            "cid": comp_id,
            "shot_id": sid,
            "width": width,
            "height": height,
            "is_vertical": is_vertical,
            "fps": fps,
            "duration": duration,
            "anim_duration": anim_duration,
            "fonts": config["fonts"],
            "palette": config["palette"],
            "alt_text": shot.get("prompt") or shot.get("anchor") or sid,
            "template_name": tmpl_name,
            "ambient_layer": select_ambient_layer(shot, idx, config),
            "transition_style": "",
            "prev_image_src": "",
            "trans_dur": trans_dur,
            "trans_clip_dur": round(trans_dur + 0.05, 2),
            "teaser": {"enabled": False},
        }
        ctx.update(
            _overlay_context(shot, idx, chapter_num, ch["title"], duration, config, captions_burned_in)
        )

        # Chapter teaser flash on the final shot of ch01..ch06
        if idx == len(timed_shots) - 1 and next_ch is not None:
            teaser = _pick_next_chapter_teaser(slug, next_ch, duration, config)
            if teaser.get("enabled"):
                _copy_if_different(teaser["src_path"], assets_img_dir / teaser["src_path"].name)
                ctx["teaser"] = teaser

        use_template = tmpl_name
        img_ref = shot.get("image")
        cur_image_rel = ""
        has_cutout = False

        if tmpl_name == "map":
            map_svg_src = resolve_image_path(slug, config["map"]["base_svg"], config)
            if map_svg_src.exists():
                _copy_if_different(map_svg_src, assets_maps_dir / map_svg_src.name)
                ctx["map_src"] = f"assets/maps/{map_svg_src.name}"
                ctx.update(build_map_context(shot, duration, config["map"], view_width=width, view_height=height))
                ctx["hud_start"] = 0.35
                ctx["hud_duration"] = round(max(0.5, duration - 0.35), 2)
                ctx["hud_badge_in"] = 0.45
            else:
                use_template = "placeholder"
                ctx["missing_image_name"] = config["map"]["base_svg"]
                ctx["placeholder_desc"] = shot.get("prompt") or "Natural Earth Map Base"
        else:
            if img_ref:
                src_img = resolve_image_path(slug, img_ref, config)
                if src_img.exists():
                    dst_name = src_img.name
                    _copy_if_different(src_img, assets_img_dir / dst_name)
                    cur_image_rel = f"assets/images/{dst_name}"
                    ctx["image_src"] = cur_image_rel
                elif tmpl_name not in ("title_card", "quote_card"):
                    use_template = "placeholder"
                    ctx["missing_image_name"] = img_ref
                    ctx["placeholder_desc"] = shot.get("prompt") or shot.get("anchor") or sid
            elif tmpl_name not in ("title_card", "quote_card"):
                use_template = "placeholder"
                ctx["missing_image_name"] = f"images/{sid}.png"
                ctx["placeholder_desc"] = shot.get("prompt") or sid

        if use_template == "parallax":
            cutout_src = resolve_cutout_path(slug, sid, config)
            if cutout_src.exists():
                _copy_if_different(cutout_src, assets_img_dir / cutout_src.name)
                ctx["fg_cutout_src"] = f"assets/images/{cutout_src.name}"
                has_cutout = True
            else:
                ctx["fg_cutout_src"] = ""

        # Incoming paper transition when image differs from previous shot
        if (
            trans_enabled
            and idx > 0
            and prev_image_rel
            and cur_image_rel
            and prev_image_rel != cur_image_rel
            and use_template not in ("map", "placeholder")
        ):
            ctx["transition_style"] = trans_styles[(idx - 1) % len(trans_styles)]
            ctx["prev_image_src"] = prev_image_rel

        if cur_image_rel:
            prev_image_rel = cur_image_rel
        else:
            prev_image_rel = ""

        # Pause-aware 3-4s beats for image shots
        focus_pts = focus_map.get(img_ref or "", []) if img_ref else []
        ctx["beats"] = plan_shot_beats(
            shot, ts.start, ts.end, words, focus_pts, has_cutout, config, video_format=video_format
        )

        # Optional per-shot SFX
        sfx_spec = shot.get("sfx")
        if sfx_spec and (config.get("audio_mix") or {}).get("enabled", False):
            sfx_file = sfx_spec["file"] if isinstance(sfx_spec, dict) else str(sfx_spec)
            sfx_vol = (
                float(sfx_spec.get("volume", config["audio_mix"].get("default_sfx_volume", 0.45)))
                if isinstance(sfx_spec, dict)
                else float(config["audio_mix"].get("default_sfx_volume", 0.45))
            )
            sfx_src = REPO_ROOT / str(config["audio_mix"].get("sfx_dir", "audio-library/sfx")) / sfx_file
            if sfx_src.exists():
                _copy_if_different(sfx_src, assets_sfx_dir / sfx_src.name)
                sfx_dur = min(duration, round(probe_duration(sfx_src, config), 2))
                sfx_tracks.append(
                    {
                        "id": f"sfx-{comp_id}",
                        "src": f"assets/sfx/{sfx_src.name}",
                        "start": round(ts.start + cold_offset, 2),
                        "duration": sfx_dur,
                        "volume": sfx_vol,
                    }
                )
            else:
                print(f"[{cid_ch}] WARNING {sid}: SFX file not found in audio-library/sfx/: {sfx_file}")

        html_out = env.get_template(f"{use_template}.html").render(**ctx)
        (comp_dir / f"{comp_id}.html").write_text(html_out, encoding="utf-8")

        index_shots.append(
            {
                "comp_id": comp_id,
                "shot_id": sid,
                "start": round(ts.start + cold_offset, 2),
                "duration": duration,
            }
        )

    total_duration = round(
        max((s["start"] + s["duration"] for s in index_shots), default=(audio_dur + cold_offset)), 2
    )

    # Captions (aligned to script.md spelling + Whisper timings)
    caption_groups: list[dict[str, Any]] = []
    has_captions = False
    if words and script_body:
        aligned = align_script_to_whisper(script_body, words, time_offset=cold_offset)
        if is_vertical:
            caption_groups = build_vertical_caption_groups(
                aligned,
                words_per_cue=int(v_cfg.get("words_per_cue", cap_cfg.get("shorts_words_per_cue", 2))),
            )
        else:
            caption_groups = build_caption_groups(
                aligned,
                max_lines=int(cap_cfg.get("max_lines", 2)),
                max_chars_per_line=int(cap_cfg.get("max_chars_per_line", 42)),
            )
        if captions_burned_in and caption_groups:
            has_captions = True
            cap_html = env.get_template("captions.html").render(
                width=width,
                height=height,
                is_vertical=is_vertical,
                caption_font_size=int(v_cfg.get("caption_font_size", 58)),
                caption_bottom_px=int(v_cfg.get("caption_bottom_px", 280)),
                groups=caption_groups,
                fonts=config["fonts"],
                text_color=cap_cfg.get("text_color", "#F7EED7"),
                highlight_color=cap_cfg.get("highlight_color", "#D9A760"),
            )
            (comp_dir / "captions.html").write_text(cap_html, encoding="utf-8")

    # Music bed (optional, off by default)
    music_track = None
    music_src = _find_music_file(slug, ch, data, config)
    if music_src:
        _copy_if_different(music_src, assets_audio_dir / music_src.name)
        mix_cfg = config["audio_mix"]
        music_track = {
            "src": f"assets/audio/{music_src.name}",
            "fade": float(mix_cfg.get("fade_seconds", 1.5)),
            "automation": _build_music_automation(
                words,
                total_duration,
                cold_offset,
                float(mix_cfg.get("music_db", -24.0)),
                float(mix_cfg.get("duck_pause_db", -14.0)),
            ),
        }

    index_html = env.get_template("chapter_index.html").render(
        width=width,
        height=height,
        fps=fps,
        total_duration=total_duration,
        cold_open=cold_open_ctx,
        shots=index_shots,
        has_captions=has_captions,
        audio_src=audio_src_rel,
        narration_start=round(cold_offset, 2),
        audio_duration=audio_dur,
        music_track=music_track,
        sfx_tracks=sfx_tracks,
        fonts=config["fonts"],
        palette=config["palette"],
    )
    (ch_dir / "index.html").write_text(index_html, encoding="utf-8")

    chk = run_hyperframes(["check", "--json"], config, cwd=ch_dir, capture=True)
    ok = chk.returncode == 0
    if not ok:
        print(f"[{cid_ch}] HyperFrames check reported issues:\n{chk.stdout}\n{chk.stderr}")
    else:
        beat_count = sum(
            len(plan_shot_beats(ts.shot, ts.start, ts.end, words, focus_map.get(ts.shot.get("image") or "", []), False, config, video_format=video_format))
            for ts in timed_shots
        )
        print(
            f"[{cid_ch}] Built {len(index_shots)} shots / {beat_count} beats ({total_duration:.2f}s)"
            + (" + cold_open" if cold_open_ctx else "")
            + (" + captions" if has_captions else "")
            + f" -> {ch_dir.relative_to(REPO_ROOT)} [check OK]"
        )
    return ok, ch_dir, caption_groups, total_duration


def run_build(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    video_format: str = "landscape",
) -> int:
    if video_format == "vertical" and not (config.get("vertical") or {}).get("enabled", True):
        print("Vertical format is disabled in config.yaml.")
        return 1
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    templates_dir = REPO_ROOT / config["paths"]["templates_dir"]
    env = Environment(loader=FileSystemLoader(str(templates_dir)), autoescape=False)
    script_bodies = get_script_chapter_bodies(fdir / "script.md")
    focus_map = load_focus_map(slug, config)

    all_ok = True
    chapters = data.get("chapters", [])
    srt_tracks: list[tuple[float, list[dict[str, Any]]]] = []
    crossfade = float(config["video"].get("crossfade_length", 0.5))
    cum_offset = 0.0

    for i, ch in enumerate(chapters, start=1):
        cid = ch["id"]
        next_ch = chapters[i] if i < len(chapters) else None
        if chapter_filter and cid != chapter_filter:
            # Still compute SRT offset if audio exists
            wav = fdir / "audio" / f"{cid}.wav"
            jsn = fdir / "audio" / f"{cid}.json"
            if wav.exists() and jsn.exists() and script_bodies.get(cid):
                dur = probe_duration(wav, config)
                words = load_whisper_words(jsn)
                off = float((config.get("hooks") or {}).get("cold_open", {}).get("duration", 4.0)) if (i == 1 and (config.get("hooks") or {}).get("cold_open", {}).get("enabled", False)) else 0.0
                aligned = align_script_to_whisper(script_bodies[cid], words, time_offset=off)
                grps = build_caption_groups(aligned)
                srt_tracks.append((cum_offset, grps))
                cum_offset = max(0.0, cum_offset + dur + off - crossfade)
            continue

        ok, _, cap_groups, ch_dur = build_chapter(
            slug,
            data,
            ch,
            next_ch,
            i,
            script_bodies.get(cid, ""),
            focus_map,
            config,
            env,
            video_format=video_format,
        )
        if cap_groups:
            srt_tracks.append((cum_offset, cap_groups))
        cum_offset = max(0.0, cum_offset + ch_dur - crossfade)
        if not ok:
            all_ok = False

    if (config.get("captions") or {}).get("export_srt", True) and srt_tracks:
        srt_path = export_film_srt(slug, srt_tracks, fdir / "captions.srt")
        print(f"Exported YouTube captions -> {srt_path.relative_to(REPO_ROOT)}")

    return 0 if all_ok else 1
