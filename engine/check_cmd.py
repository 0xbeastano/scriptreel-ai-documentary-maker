"""`check` step: validate shots.json schema, missing images/audio, anchor timings, durations, and pattern interrupts."""

from __future__ import annotations

from typing import Any

from .common import (
    VALID_MODELS,
    VALID_TEMPLATES,
    film_dir,
    load_shots,
    parse_mm_ss,
    probe_duration,
    resolve_image_path,
)
from .timing import compute_chapter_timings, load_whisper_words


def run_check(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
) -> int:
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)

    errors: list[str] = []
    warnings: list[str] = []
    missing_images: list[tuple[str, str]] = []
    missing_audio: list[str] = []
    duration_flags: list[str] = []
    unmatched_anchors: list[str] = []
    unknown_templates: list[str] = []
    pattern_flags: list[str] = []

    if not isinstance(data.get("film"), str) or not data["film"].strip():
        errors.append("Top-level 'film' slug must be a non-empty string.")
    chapters = data.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        errors.append("Top-level 'chapters' must be a non-empty list.")
        chapters = []

    for idx, sh in enumerate(data.get("shorts") or []):
        if not isinstance(sh, dict):
            errors.append(f"shorts[{idx}] must be an object.")
            continue
        for req in ("start", "end", "hook"):
            if not sh.get(req):
                errors.append(f"shorts[{idx}] missing '{req}'.")
        if sh.get("start") and sh.get("end"):
            try:
                s_t = parse_mm_ss(sh["start"])
                e_t = parse_mm_ss(sh["end"])
                if e_t <= s_t:
                    errors.append(f"shorts[{idx}] end ({sh['end']}) <= start ({sh['start']}).")
            except ValueError as exc:
                errors.append(f"shorts[{idx}] invalid timestamp: {exc}")

    min_dur = float(config["video"].get("shot_duration_min", 5.0))
    max_dur = float(config["video"].get("shot_duration_max", 18.0))
    max_pi_gap = float((config.get("hooks") or {}).get("pattern_interrupt_max_sec", 75.0))
    auto_title = bool(config["video"].get("auto_chapter_title_overlay", True))

    seen_shot_ids: set[str] = set()
    total_shots = 0

    for ch in chapters:
        cid = ch.get("id", "")
        if chapter_filter and cid != chapter_filter:
            continue
        if not cid or not ch.get("title"):
            errors.append(f"Chapter missing 'id' or 'title': {ch}")
            continue
        shots = ch.get("shots")
        if not isinstance(shots, list) or not shots:
            errors.append(f"Chapter {cid} has no shots.")
            continue

        for shot in shots:
            total_shots += 1
            sid = shot.get("id", "<missing-id>")
            if sid in seen_shot_ids:
                errors.append(f"Duplicate shot id: {sid}")
            seen_shot_ids.add(sid)

            tmpl = shot.get("template")
            if tmpl not in VALID_TEMPLATES:
                unknown_templates.append(f"{sid}: unknown template '{tmpl}'")

            model = shot.get("model")
            if model is not None and model not in VALID_MODELS:
                errors.append(f"{sid}: invalid model '{model}' (must be flash|pro)")

            if not shot.get("anchor") and tmpl != "title_card":
                warnings.append(f"{sid}: empty 'anchor' text")

            img_ref = shot.get("image")
            if tmpl == "map":
                map_svg = resolve_image_path(slug, config["map"]["base_svg"], config)
                if not map_svg.exists():
                    missing_images.append((sid, str(map_svg)))
                m_obj = shot.get("map") or {}
                pins = m_obj.get("pins") or []
                pin_names = {p.get("name") for p in pins if isinstance(p, dict)}
                for p_idx, p in enumerate(pins):
                    if "name" not in p or "lat" not in p or "lon" not in p:
                        errors.append(f"{sid}: map.pins[{p_idx}] must include name, lat, lon")
                for r_idx, r in enumerate(m_obj.get("routes") or []):
                    if r.get("from") not in pin_names and ("from_lat" not in r or "from_lon" not in r):
                        errors.append(f"{sid}: map.routes[{r_idx}] unknown 'from' pin '{r.get('from')}'")
                    if r.get("to") not in pin_names and ("to_lat" not in r or "to_lon" not in r):
                        errors.append(f"{sid}: map.routes[{r_idx}] unknown 'to' pin '{r.get('to')}'")
            elif img_ref:
                img_path = resolve_image_path(slug, img_ref, config)
                if not img_path.exists():
                    missing_images.append((sid, img_ref))
            elif tmpl not in ("title_card", "quote_card"):
                errors.append(f"{sid}: template '{tmpl}' requires 'image'")

        wav_path = fdir / "audio" / f"{cid}.wav"
        json_path = fdir / "audio" / f"{cid}.json"
        if not wav_path.exists():
            missing_audio.append(f"{cid}: missing {wav_path.relative_to(fdir)}")
        if not json_path.exists():
            missing_audio.append(f"{cid}: missing {json_path.relative_to(fdir)}")

        if wav_path.exists() and json_path.exists():
            words = load_whisper_words(json_path)
            dur = probe_duration(wav_path, config)
            timed = compute_chapter_timings(shots, words, dur)

            # Pattern interrupt check (>75s without map, quote_card, or title_card)
            last_pi_time = 0.0
            last_pi_shot = timed[0].shot["id"] if timed else cid
            mid_candidate = None
            for idx_t, ts in enumerate(timed):
                if not ts.match.found:
                    unmatched_anchors.append(
                        f"{ts.shot['id']}: anchor not found -> '{ts.match.anchor}' (best={ts.match.confidence})"
                    )
                if ts.duration < min_dur or ts.duration > max_dur:
                    duration_flags.append(
                        f"{ts.shot['id']}: {ts.duration:.2f}s (outside {min_dur:.0f}s-{max_dur:.0f}s)"
                    )

                tmpl_t = ts.shot.get("template")
                is_interrupt = tmpl_t in ("map", "quote_card", "title_card") or (
                    idx_t == 0 and auto_title
                )
                if is_interrupt:
                    gap = ts.start - last_pi_time
                    if gap > max_pi_gap:
                        sug = mid_candidate or ts.shot["id"]
                        pattern_flags.append(
                            f"{cid}: {gap:.1f}s without map/quote_card/title_card "
                            f"({last_pi_shot} -> {ts.shot['id']}); consider converting {sug}"
                        )
                    last_pi_time = ts.end
                    last_pi_shot = ts.shot["id"]
                    mid_candidate = None
                else:
                    if mid_candidate is None and (ts.start - last_pi_time) >= max_pi_gap * 0.5:
                        mid_candidate = ts.shot["id"]

            # Trailing gap at end of chapter
            if timed:
                tail_gap = timed[-1].end - last_pi_time
                if tail_gap > max_pi_gap:
                    sug = mid_candidate or timed[len(timed) // 2].shot["id"]
                    pattern_flags.append(
                        f"{cid}: {tail_gap:.1f}s without map/quote_card/title_card "
                        f"after {last_pi_shot}; consider converting {sug} to map or quote_card"
                    )

    print(f"=== CHECK: {slug}" + (f" ({chapter_filter})" if chapter_filter else "") + " ===")
    print(f"Shots checked: {total_shots}")

    if unknown_templates:
        print(f"\n[ERROR] Unknown templates ({len(unknown_templates)}):")
        for item in unknown_templates:
            print(f"  - {item}")

    if errors:
        print(f"\n[ERROR] Schema errors ({len(errors)}):")
        for err in errors:
            print(f"  - {err}")

    if unmatched_anchors:
        print(f"\n[WARN/FAIL] Unmatched anchors ({len(unmatched_anchors)}):")
        for ua in unmatched_anchors:
            print(f"  - {ua}")

    if missing_audio:
        print(f"\n[MISSING AUDIO] ({len(missing_audio)}):")
        for ma in missing_audio:
            print(f"  - {ma}")

    if missing_images:
        unique_refs = sorted({ref for _, ref in missing_images})
        print(f"\n[MISSING IMAGES] {len(missing_images)} shots ({len(unique_refs)} unique files):")
        for sid, ref in missing_images:
            print(f"  - {sid}: {ref}")

    if duration_flags:
        print(f"\n[DURATION WARNING] Shots <{min_dur:.0f}s or >{max_dur:.0f}s ({len(duration_flags)}):")
        for df in duration_flags:
            print(f"  - {df}")

    if pattern_flags:
        print(f"\n[PATTERN INTERRUPT] Gaps >{max_pi_gap:.0f}s ({len(pattern_flags)}):")
        for pf in pattern_flags:
            print(f"  - {pf}")

    if warnings:
        print(f"\n[WARNINGS] ({len(warnings)}):")
        for w in warnings:
            print(f"  - {w}")

    has_fatal = bool(errors or unknown_templates or unmatched_anchors)
    if not has_fatal:
        print("\nSchema & anchor check PASSED.")
    return 1 if has_fatal else 0
