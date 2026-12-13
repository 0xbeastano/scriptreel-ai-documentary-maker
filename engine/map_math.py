"""Mercator projection math and automatic camera/route/label layout for Natural Earth maps."""

from __future__ import annotations

import math
from typing import Any

# Named region presets in (lat_min, lat_max, lon_min, lon_max)
REGION_BOUNDS: dict[str, tuple[float, float, float, float]] = {
    "northern_britain": (54.4, 57.6, -7.8, 0.2),
    "north_sea": (52.5, 61.2, -3.5, 9.0),
    "english_channel": (49.2, 57.2, -4.2, 7.2),
    "norway_dorset": (49.5, 61.2, -4.5, 8.5),
    "southern_england": (50.5, 53.3, -2.5, 2.5),
    "baltic": (55.5, 60.5, 14.5, 24.5),
    "british_isles": (51.5, 58.2, -8.5, 1.5),
    "north_sea_full": (49.5, 61.0, -5.0, 24.5),
}


def _merc_y(lat: float) -> float:
    return math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))


def latlon_to_svg(lat: float, lon: float, map_cfg: dict[str, Any]) -> tuple[float, float]:
    """Convert geographic (lat, lon) to SVG pixel (x, y) matching map-north-sea-europe.svg."""
    w = float(map_cfg.get("width", 1920))
    h = float(map_cfg.get("height", 1080))
    lon_min = float(map_cfg.get("lon_min", -14.0))
    lon_max = float(map_cfg.get("lon_max", 30.5))
    lat_min = float(map_cfg.get("lat_min", 47.5081))
    lat_max = float(map_cfg.get("lat_max", 61.8))

    x = (lon - lon_min) / (lon_max - lon_min) * w
    m_min = _merc_y(lat_min)
    m_max = _merc_y(lat_max)
    y = (m_max - _merc_y(lat)) / (m_max - m_min) * h
    return round(x, 1), round(y, 1)


def _camera_for_box(
    xs: list[float],
    ys: list[float],
    width: float = 1920.0,
    height: float = 1080.0,
    padding: float = 1.42,
) -> tuple[float, float, float]:
    """Compute (scale, tx, ty) to frame all points cleanly on screen."""
    if not xs or not ys:
        return 1.0, 0.0, 0.0
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(140.0, max_x - min_x)
    span_y = max(90.0, max_y - min_y)

    scale = min(width / (span_x * padding), height / (span_y * padding))
    scale = max(1.05, min(3.6, scale))

    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    tx = width / 2.0 - cx * scale
    ty = height / 2.0 - cy * scale

    # Clamp camera so the 1920x1080 SVG always covers the viewport (no blank margins)
    tx = min(0.0, max(width * (1.0 - scale), tx))
    ty = min(0.0, max(height * (1.0 - scale), ty))
    return round(scale, 3), round(tx, 1), round(ty, 1)


def _curved_path(x1: float, y1: float, x2: float, y2: float) -> str:
    """Create a subtle arched quadratic Bezier curve between two map points."""
    mx = (x1 + x2) / 2.0
    my = (y1 + y2) / 2.0
    dx = x2 - x1
    dy = y2 - y1
    dist = math.hypot(dx, dy) or 1.0
    # Slight upward arc proportional to distance
    lift = min(42.0, max(12.0, dist * 0.14))
    nx = -dy / dist
    ny = dx / dist
    # Prefer arching northward (negative y) when nearly horizontal
    if ny > 0 and abs(dx) > abs(dy):
        nx, ny = -nx, -ny
    cx = round(mx + nx * lift * 0.45, 1)
    cy = round(my - abs(lift), 1)
    return f"M {x1} {y1} Q {cx} {cy} {x2} {y2}"


def build_map_context(
    shot: dict[str, Any],
    duration: float,
    map_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compute SVG pin coordinates, routes, camera keyframes, and HTML label positions."""
    m = shot.get("map") or {}
    w = float(map_cfg.get("width", 1920))
    h = float(map_cfg.get("height", 1080))

    raw_pins = m.get("pins") or []
    pin_lookup: dict[str, tuple[float, float]] = {}
    pins_ctx: list[dict[str, Any]] = []

    box_xs: list[float] = []
    box_ys: list[float] = []

    crop_name = str(m.get("crop", "")).strip().lower()
    if crop_name in REGION_BOUNDS:
        la1, la2, lo1, lo2 = REGION_BOUNDS[crop_name]
        x1, y1 = latlon_to_svg(la1, lo1, map_cfg)
        x2, y2 = latlon_to_svg(la2, lo2, map_cfg)
        box_xs.extend([x1, x2])
        box_ys.extend([y1, y2])
    elif isinstance(m.get("bounds"), dict):
        b = m["bounds"]
        x1, y1 = latlon_to_svg(b["lat_min"], b["lon_min"], map_cfg)
        x2, y2 = latlon_to_svg(b["lat_max"], b["lon_max"], map_cfg)
        box_xs.extend([x1, x2])
        box_ys.extend([y1, y2])

    for i, p in enumerate(raw_pins):
        sx, sy = latlon_to_svg(float(p["lat"]), float(p["lon"]), map_cfg)
        name = str(p["name"])
        pin_lookup[name] = (sx, sy)
        if not box_xs or crop_name not in REGION_BOUNDS:
            box_xs.append(sx)
            box_ys.append(sy)
        pins_ctx.append(
            {
                "name": name,
                "label": str(p.get("label", name)),
                "kind": str(p.get("kind", "pin")),
                "svg_x": sx,
                "svg_y": sy,
                "radius": 4.8 if i == 0 else 5.2,
                "fill": "#D9A760" if i == len(raw_pins) - 1 else "#9E4A36",
                "stroke": "#3E3228" if i == len(raw_pins) - 1 else "#F7EED7",
            }
        )

    base_scale, base_tx, base_ty = _camera_for_box(box_xs, box_ys, w, h)
    # Gentle eased camera push-in or pan across the map shot
    motion = str(m.get("motion", "zoom_in")).lower()
    if motion == "zoom_out":
        s_from = min(3.8, round(base_scale * 1.14, 3))
        s_to = base_scale
    elif motion == "pan_right":
        s_from = base_scale
        s_to = min(3.8, round(base_scale * 1.06, 3))
    else:
        s_from = max(1.0, round(base_scale * 0.92, 3))
        s_to = min(3.8, round(base_scale * 1.08, 3))

    cx = (min(box_xs) + max(box_xs)) / 2.0 if box_xs else w / 2.0
    cy = (min(box_ys) + max(box_ys)) / 2.0 if box_ys else h / 2.0

    def _clamp_cam(sc: float, dx: float = 0.0) -> dict[str, float]:
        tx = w / 2.0 - cx * sc + dx
        ty = h / 2.0 - cy * sc
        tx = min(0.0, max(w * (1.0 - sc), tx))
        ty = min(0.0, max(h * (1.0 - sc), ty))
        return {"scale": round(sc, 3), "x": round(tx, 1), "y": round(ty, 1)}

    cam_from = _clamp_cam(s_from, dx=35.0 if motion == "pan_right" else 0.0)
    cam_to = _clamp_cam(s_to, dx=-35.0 if motion == "pan_right" else 0.0)
    mid_scale = (cam_from["scale"] + cam_to["scale"]) / 2.0
    mid_tx = (cam_from["x"] + cam_to["x"]) / 2.0
    mid_ty = (cam_from["y"] + cam_to["y"]) / 2.0

    # Place HTML pin labels cleanly in safe area without colliding
    placed_boxes: list[tuple[float, float, float, float]] = []
    # Reserve top-left badge zone if overlay label/date exists
    overlay = shot.get("overlay") or {}
    if overlay.get("label") or overlay.get("date"):
        placed_boxes.append((170.0, 90.0, 860.0, 250.0))

    n_pins = max(1, len(pins_ctx))
    for i, pin in enumerate(pins_ctx):
        vx = pin["svg_x"] * mid_scale + mid_tx
        vy = pin["svg_y"] * mid_scale + mid_ty
        est_w = min(460.0, max(150.0, len(pin["label"]) * 18.0 + 48.0))
        est_h = 60.0

        # Try candidate offsets around pin: below-right, above-left, below-left, above-right
        candidates = [
            (vx + 22, vy + 24),
            (vx - est_w * 0.5, vy - 84),
            (vx - est_w - 20, vy + 18),
            (vx + 22, vy - 74),
        ]
        chosen_x, chosen_y = candidates[0]
        for cx_cand, cy_cand in candidates:
            cx_c = max(192.0, min(w - 192.0 - est_w, cx_cand))
            cy_c = max(108.0, min(h - 210.0 - est_h, cy_cand))
            overlaps = any(
                not (cx_c + est_w + 14 < bx1 or cx_c > bx2 + 14 or cy_c + est_h + 10 < by1 or cy_c > by2 + 10)
                for bx1, by1, bx2, by2 in placed_boxes
            )
            if not overlaps:
                chosen_x, chosen_y = cx_c, cy_c
                break
        else:
            chosen_x = max(192.0, min(w - 192.0 - est_w, vx - est_w / 2.0))
            chosen_y = max(108.0, min(h - 210.0 - est_h, vy + 28 + i * 72))

        placed_boxes.append((chosen_x, chosen_y, chosen_x + est_w, chosen_y + est_h))
        pin["label_x"] = round(chosen_x)
        pin["label_y"] = round(chosen_y)
        appear = round(min(duration * 0.55, 0.8 + i * (duration * 0.38 / n_pins)), 2)
        pin["appear_at"] = appear
        pin["label_at"] = round(appear + 0.2, 2)

    raw_routes = m.get("routes") or []
    routes_ctx: list[dict[str, Any]] = []
    dest_pin_times: dict[str, float] = {}
    for i, r in enumerate(raw_routes):
        from_name = str(r["from"])
        to_name = str(r["to"])
        if from_name in pin_lookup:
            x1, y1 = pin_lookup[from_name]
        elif "from_lat" in r and "from_lon" in r:
            x1, y1 = latlon_to_svg(float(r["from_lat"]), float(r["from_lon"]), map_cfg)
        else:
            continue
        if to_name in pin_lookup:
            x2, y2 = pin_lookup[to_name]
        elif "to_lat" in r and "to_lon" in r:
            x2, y2 = latlon_to_svg(float(r["to_lat"]), float(r["to_lon"]), map_cfg)
        else:
            continue

        draw_at = round(min(duration * 0.42, 1.35 + i * 0.9), 2)
        draw_dur = round(min(2.3, max(0.85, duration - draw_at - 1.1)), 2)
        dest_pin_times[to_name] = round(draw_at + draw_dur - 0.15, 2)
        routes_ctx.append(
            {
                "from": from_name,
                "to": to_name,
                "dashed": bool(r.get("dashed", False)),
                "path_d": _curved_path(x1, y1, x2, y2),
                "color": "#9E4A36" if i == 0 else "#D9A760",
                "stroke_width": 3.4,
                "draw_at": draw_at,
                "draw_duration": draw_dur,
            }
        )

    # Sequence origin/region pins early, and destination pins right as their route lands
    for i, pin in enumerate(pins_ctx):
        if pin["kind"] == "region":
            pin["appear_at"] = 0.7
            pin["label_at"] = 0.85
        elif pin["name"] in dest_pin_times:
            t_arr = min(round(duration - 0.8, 2), dest_pin_times[pin["name"]])
            pin["appear_at"] = max(0.6, t_arr)
            pin["label_at"] = round(pin["appear_at"] + 0.15, 2)
        else:
            pin["appear_at"] = round(min(1.0, 0.75 + i * 0.2), 2)
            pin["label_at"] = round(pin["appear_at"] + 0.2, 2)

    return {
        "cam_from": cam_from,
        "cam_to": cam_to,
        "map_pins": pins_ctx,
        "map_routes": routes_ctx,
    }
