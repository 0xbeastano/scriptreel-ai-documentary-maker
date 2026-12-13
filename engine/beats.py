"""Pause-aware shot -> beat splitting, focal-point Ken Burns framing, and ambient motion."""

from __future__ import annotations

from typing import Any

# Rule-of-thirds fallback points when focus.json has no entry for an image
FALLBACK_FOCUS_POINTS: list[dict[str, Any]] = [
    {"x": 0.50, "y": 0.50, "label": "center"},
    {"x": 0.34, "y": 0.42, "label": "left third"},
    {"x": 0.66, "y": 0.42, "label": "right third"},
    {"x": 0.36, "y": 0.60, "label": "lower left"},
    {"x": 0.64, "y": 0.60, "label": "lower right"},
]

MOVE_ROTATION = ["wide", "push_in", "pan_right", "zoom_out", "pan_left"]


def _clamp_offset(scale: float, fx: float, fy: float, width: int = 1920, height: int = 1080) -> tuple[float, float]:
    """Compute GSAP (x, y) centering (fx, fy) while keeping plate covering full viewport."""
    max_dx = (width / 2.0) * (scale - 1.0)
    max_dy = (height / 2.0) * (scale - 1.0)
    dx = (0.5 - fx) * width * scale
    dy = (0.5 - fy) * height * scale
    cx = max(-max_dx, min(max_dx, dx))
    cy = max(-max_dy, min(max_dy, dy))
    return round(cx, 1), round(cy, 1)


def _find_pause_splits(
    shot_start: float,
    shot_end: float,
    num_beats: int,
    words: list[dict[str, Any]],
    beat_min: float,
    beat_max: float,
) -> list[float]:
    """Return strictly increasing absolute split timestamps falling between Whisper words."""
    if num_beats <= 1:
        return []

    # Collect all inter-word boundaries inside [shot_start, shot_end]
    boundaries: list[tuple[float, float]] = []  # (cut_time, gap_seconds)
    in_shot = [w for w in words if w["end"] > shot_start + 0.2 and w["start"] < shot_end - 0.2]
    for i in range(len(in_shot) - 1):
        gap = max(0.0, in_shot[i + 1]["start"] - in_shot[i]["end"])
        t_cut = round((in_shot[i]["end"] + in_shot[i + 1]["start"]) / 2.0, 2)
        boundaries.append((t_cut, gap))

    dur = shot_end - shot_start
    splits: list[float] = []
    prev_t = shot_start
    min_seg = max(2.0, beat_min - 0.6)

    for k in range(1, num_beats):
        remaining_beats = num_beats - k + 1
        target_t = shot_start + k * (dur / num_beats)
        # Earliest and latest allowed cut so remaining segments stay viable
        lo = prev_t + min_seg
        hi = shot_end - remaining_beats * min_seg + min_seg
        if lo >= hi:
            break

        best_t = None
        best_score = -1e9
        for bt, gap in boundaries:
            if bt < lo or bt > hi:
                continue
            dist = abs(bt - target_t)
            # Prefer close to target AND natural pauses (gap >= 0.08s)
            score = -dist + min(0.8, gap * 2.5)
            if score > best_score:
                best_score = score
                best_t = bt

        if best_t is None:
            # No word boundary inside narrow window: pick nearest boundary inside (prev_t+1.5, shot_end-1.5)
            fallback_cands = [bt for bt, _ in boundaries if prev_t + 1.5 <= bt <= shot_end - 1.5]
            if fallback_cands:
                best_t = min(fallback_cands, key=lambda bt: abs(bt - target_t))
            else:
                best_t = round(min(hi, max(lo, target_t)), 2)

        splits.append(round(best_t, 2))
        prev_t = best_t

    return splits


def _match_focus(focus_name: str | None, pts: list[dict[str, Any]], idx: int) -> dict[str, Any]:
    if focus_name:
        q = focus_name.strip().lower()
        for p in pts:
            if q in p["label"].lower():
                return p
    return pts[idx % len(pts)]


def _frame_move(
    move: str,
    pt: dict[str, Any],
    next_pt: dict[str, Any],
    width: int,
    height: int,
) -> tuple[dict[str, float], dict[str, float]]:
    fx, fy = float(pt["x"]), float(pt["y"])
    nx, ny = float(next_pt["x"]), float(next_pt["y"])

    if move == "wide":
        return {"scale": 1.0, "x": 0.0, "y": 0.0}, {"scale": 1.07, "x": 0.0, "y": 0.0}
    if move == "push_in":
        x1, y1 = _clamp_offset(1.06, fx, fy, width, height)
        x2, y2 = _clamp_offset(1.28, fx, fy, width, height)
        return {"scale": 1.06, "x": x1, "y": y1}, {"scale": 1.28, "x": x2, "y": y2}
    if move == "zoom_out":
        x1, y1 = _clamp_offset(1.24, fx, fy, width, height)
        return {"scale": 1.24, "x": x1, "y": y1}, {"scale": 1.02, "x": 0.0, "y": 0.0}
    if move == "pan_left":
        s = 1.20
        x1, y1 = _clamp_offset(s, max(fx, nx, 0.62), fy, width, height)
        x2, y2 = _clamp_offset(s, min(fx, nx, 0.36), ny, width, height)
        if abs(x2 - x1) < 35:
            max_dx = (width / 2.0) * (s - 1.0)
            x1, x2 = round(max_dx * 0.7, 1), round(-max_dx * 0.7, 1)
        return {"scale": s, "x": x1, "y": y1}, {"scale": s, "x": x2, "y": y2}
    if move == "pan_right":
        s = 1.20
        x1, y1 = _clamp_offset(s, min(fx, nx, 0.36), fy, width, height)
        x2, y2 = _clamp_offset(s, max(fx, nx, 0.62), ny, width, height)
        if abs(x2 - x1) < 35:
            max_dx = (width / 2.0) * (s - 1.0)
            x1, x2 = round(-max_dx * 0.7, 1), round(max_dx * 0.7, 1)
        return {"scale": s, "x": x1, "y": y1}, {"scale": s, "x": x2, "y": y2}
    # parallax default move
    return {"scale": 1.04, "x": 16.0, "y": 0.0}, {"scale": 1.12, "x": -16.0, "y": -6.0}


def plan_shot_beats(
    shot: dict[str, Any],
    shot_start: float,
    shot_end: float,
    words: list[dict[str, Any]],
    focus_points: list[dict[str, Any]] | None,
    has_cutout: bool,
    config: dict[str, Any],
    video_format: str = "landscape",
) -> list[dict[str, Any]]:
    """Split a shot into 3-4s pause-aligned beats with non-repeating camera moves."""
    beats_cfg = config.get("beats") or {}
    enabled = bool(beats_cfg.get("enabled", True))
    beat_min = float(beats_cfg.get("beat_min", 3.0))
    beat_max = float(beats_cfg.get("beat_max", 4.0))
    beat_blend = float(beats_cfg.get("beat_blend", 0.2)) if (config.get("transitions") or {}).get("enabled", True) else 0.0

    if video_format == "vertical":
        v_cfg = config.get("vertical") or {}
        width = int(v_cfg.get("width", 1080))
        height = int(v_cfg.get("height", 1920))
    else:
        width = int(config["video"]["width"])
        height = int(config["video"]["height"])
    tmpl = str(shot.get("template", "zoom_in"))
    dur = round(shot_end - shot_start, 2)
    pts = focus_points if focus_points else FALLBACK_FOCUS_POINTS

    override = shot.get("beats")
    if not enabled or override == "off" or tmpl in ("title_card", "quote_card", "map") or dur <= beat_max:
        # Single beat matching the shot's base template
        base_move = {
            "zoom_in": "push_in",
            "zoom_out": "zoom_out",
            "pan_left": "pan_left",
            "pan_right": "pan_right",
            "parallax": "parallax",
        }.get(tmpl, "wide")
        kb_from, kb_to = _frame_move(base_move, pts[0], pts[-1], width, height)
        if isinstance(shot.get("crop"), dict):
            kb_from = shot["crop"].get("from", kb_from)
            kb_to = shot["crop"].get("to", kb_to)
        return [
            {
                "index": 0,
                "local_start": 0.0,
                "duration": dur,
                "anim_duration": round(max(0.4, dur - 0.08), 2),
                "move": base_move,
                "is_parallax": tmpl == "parallax",
                "kb_from": kb_from,
                "kb_to": kb_to,
                "blend_in": 0.0,
                "focus_label": pts[0]["label"],
            }
        ]

    # Determine number of beats
    if isinstance(override, list) and override:
        num_beats = len(override)
    else:
        target_len = (beat_min + beat_max) / 2.0
        num_beats = max(2, int(round(dur / target_len)))

    splits = _find_pause_splits(shot_start, shot_end, num_beats, words, beat_min, beat_max)
    edges = [shot_start, *splits, shot_end]
    actual_n = len(edges) - 1

    # Choose moves without repeating the same move twice in a row
    initial_move = {
        "zoom_in": "push_in",
        "zoom_out": "zoom_out",
        "pan_left": "pan_left",
        "pan_right": "pan_right",
        "parallax": "parallax" if has_cutout else "wide",
    }.get(tmpl, "wide")

    moves_pool = ["wide", "push_in", "pan_left", "pan_right", "zoom_out"]
    if has_cutout:
        moves_pool.insert(0, "parallax")

    beats_out: list[dict[str, Any]] = []
    prev_move = ""
    for i in range(actual_n):
        b_start = edges[i]
        b_end = edges[i + 1]
        local_start = round(b_start - shot_start, 2)
        b_dur = round(max(0.5, b_end - b_start), 2)

        ov_item = override[i] if (isinstance(override, list) and i < len(override)) else {}
        if isinstance(ov_item, dict) and ov_item.get("move"):
            move = str(ov_item["move"])
        elif i == 0:
            move = initial_move
        else:
            # Pick next non-repeating move
            cand_idx = (i + (1 if tmpl in ("pan_left", "zoom_out") else 0)) % len(moves_pool)
            move = moves_pool[cand_idx]
            if move == prev_move:
                move = moves_pool[(cand_idx + 1) % len(moves_pool)]
        prev_move = move

        focus_hint = ov_item.get("focus") if isinstance(ov_item, dict) else None
        pt = _match_focus(focus_hint, pts, i)
        next_pt = _match_focus(None, pts, i + 1)
        kb_from, kb_to = _frame_move(move, pt, next_pt, width, height)

        if i == 0 and isinstance(shot.get("crop"), dict):
            kb_from = shot["crop"].get("from", kb_from)
            kb_to = shot["crop"].get("to", kb_to)

        blend = min(beat_blend, round(b_dur * 0.25, 2)) if i > 0 and beat_blend > 0 else 0.0
        # Extend previous beat slightly under blend so crossfade never flashes background
        if i > 0 and blend > 0 and beats_out:
            beats_out[-1]["duration"] = round(beats_out[-1]["duration"] + blend, 2)
            beats_out[-1]["anim_duration"] = round(max(0.4, beats_out[-1]["duration"] - 0.06), 2)

        beats_out.append(
            {
                "index": i,
                "local_start": local_start,
                "duration": b_dur,
                "anim_duration": round(max(0.4, b_dur - 0.06), 2),
                "move": move,
                "is_parallax": (move == "parallax") or (tmpl == "parallax" and i == 0),
                "kb_from": kb_from,
                "kb_to": kb_to,
                "blend_in": blend,
                "focus_label": pt["label"],
            }
        )

    return beats_out


def select_ambient_layer(shot: dict[str, Any], shot_index: int, config: dict[str, Any]) -> str:
    """Pick an ambient motion overlay ('mist', 'shimmer', 'flicker', 'dust', or '')."""
    amb_cfg = (config.get("beats") or {}).get("ambient") or {}
    if not amb_cfg.get("enabled", False):
        return ""
    explicit = shot.get("ambient")
    if explicit == "off":
        return ""
    if isinstance(explicit, str) and explicit:
        return explicit
    layers = amb_cfg.get("default_layers") or ["mist", "dust"]
    if not layers:
        return ""
    tmpl = shot.get("template", "")
    if tmpl in ("map", "title_card", "quote_card"):
        return ""
    prompt_lower = (shot.get("prompt") or "").lower()
    if any(k in prompt_lower for k in ("candle", "torch", "fire", "hearth", "lantern")):
        return "flicker" if "flicker" in layers or True else layers[0]
    if any(k in prompt_lower for k in ("sea", "ocean", "wave", "surf", "tide", "water", "ship")):
        return "shimmer" if "shimmer" in layers else layers[shot_index % len(layers)]
    return layers[shot_index % len(layers)]
