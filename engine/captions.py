"""Script-aligned captions: Whisper timing + script.md spelling, phrase wrapping, SRT, and Shorts ASS."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .timing import normalize_token, tokenize_phrase
from .voice_cmd import parse_script_chapters


def clean_script_display_text(raw: str) -> str:
    """Strip [CHECK] tags, markdown emphasis, and stage notes while keeping exact script.md spelling."""
    lines: list[str] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s == "---":
            continue
        if re.match(r"^\*?Word count:", s, flags=re.IGNORECASE):
            continue
        if re.match(r"^\*\([^)]+\)\*$", s):
            continue
        s = re.sub(r"\s*\[CHECK\]", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*\*\([^)]+\)\*", "", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"\*([^*]+)\*", r"\1", s)
        s = re.sub(r"\s{2,}", " ", s).strip()
        if s:
            lines.append(s)
    return " ".join(lines)


def _split_display_tokens(text: str) -> list[dict[str, Any]]:
    """Split prose into display tokens, preserving em-dash breaks cleanly."""
    # Separate em-dashes with spaces around word edges while keeping punctuation on preceding token
    spaced = re.sub(r"—", "— ", text)
    raw_tokens = [t for t in spaced.split() if t]
    out: list[dict[str, Any]] = []
    for tok in raw_tokens:
        norm = normalize_token(tok)
        if not norm:
            # Attach lone punctuation to previous token
            if out:
                out[-1]["display"] += tok
            continue
        # Use collapsed number-word norm for matching, keeping display untouched
        norms = tokenize_phrase(tok)
        out.append(
            {
                "display": tok,
                "norm": " ".join(norms) if norms else norm,
                "sentence_end": bool(re.search(r'[.!?]["”\']?$', tok)),
                "clause_end": bool(re.search(r'[,;:—]["”\']?$', tok)),
            }
        )
    return out


def align_script_to_whisper(
    script_chapter_body: str,
    whisper_words: list[dict[str, Any]],
    time_offset: float = 0.0,
) -> list[dict[str, Any]]:
    """Align script.md display words to Whisper word timestamps using SequenceMatcher."""
    clean_text = clean_script_display_text(script_chapter_body)
    s_tokens = _split_display_tokens(clean_text)
    if not s_tokens or not whisper_words:
        return []

    s_norms = [t["norm"] for t in s_tokens]
    w_norms = [w["norm"] for w in whisper_words]

    sm = SequenceMatcher(None, s_norms, w_norms, autojunk=False)
    aligned: list[dict[str, Any]] = []

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for si, wi in zip(range(i1, i2), range(j1, j2)):
                tok = s_tokens[si]
                w = whisper_words[wi]
                aligned.append(
                    {
                        "display": tok["display"],
                        "start": round(w["start"] + time_offset, 3),
                        "end": round(max(w["end"], w["start"] + 0.06) + time_offset, 3),
                        "sentence_end": tok["sentence_end"],
                        "clause_end": tok["clause_end"],
                    }
                )
        elif tag in ("replace", "delete"):
            n_s = i2 - i1
            if j2 > j1:
                t0 = whisper_words[j1]["start"]
                t1 = whisper_words[j2 - 1]["end"]
            elif aligned:
                t0 = aligned[-1]["end"] - time_offset
                t1 = t0 + 0.25 * n_s
            else:
                t0 = whisper_words[0]["start"]
                t1 = t0 + 0.25 * n_s
            t1 = max(t1, t0 + 0.08 * n_s)
            total_chars = sum(max(1, len(s_tokens[k]["norm"])) for k in range(i1, i2))
            cur_t = t0
            for k in range(i1, i2):
                tok = s_tokens[k]
                frac = max(1, len(tok["norm"])) / max(1, total_chars)
                dur = (t1 - t0) * frac
                aligned.append(
                    {
                        "display": tok["display"],
                        "start": round(cur_t + time_offset, 3),
                        "end": round(cur_t + dur + time_offset, 3),
                        "sentence_end": tok["sentence_end"],
                        "clause_end": tok["clause_end"],
                    }
                )
                cur_t += dur
        # 'insert' (extra whisper artifacts) are skipped so script.md spelling governs

    return aligned


def _wrap_two_lines(words: list[dict[str, Any]], max_chars: int) -> list[list[dict[str, Any]]]:
    """Split a group of words into 1 or 2 balanced lines <= max_chars each."""
    full_text = " ".join(w["display"] for w in words)
    if len(full_text) <= max_chars:
        return [words]

    # Find best split point near half length, preferring clause punctuation
    best_split = 1
    best_score = 1e9
    for idx in range(1, len(words)):
        l1 = " ".join(w["display"] for w in words[:idx])
        l2 = " ".join(w["display"] for w in words[idx:])
        if len(l1) > max_chars or len(l2) > max_chars:
            continue
        imbalance = abs(len(l1) - len(l2))
        punct_bonus = -14.0 if (words[idx - 1]["clause_end"] or words[idx - 1]["sentence_end"]) else 0.0
        score = imbalance + punct_bonus
        if score < best_score:
            best_score = score
            best_split = idx

    l1_words = words[:best_split]
    l2_words = words[best_split:]
    if not l2_words:
        return [l1_words]
    return [l1_words, l2_words]


def build_caption_groups(
    aligned_words: list[dict[str, Any]],
    max_lines: int = 2,
    max_chars_per_line: int = 42,
) -> list[dict[str, Any]]:
    """Group aligned words at phrase boundaries, max 2 lines x 42 chars."""
    if not aligned_words:
        return []

    max_group_chars = max_lines * max_chars_per_line
    groups_raw: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []

    for i, w in enumerate(aligned_words):
        cand = [*cur, w]
        cand_len = len(" ".join(x["display"] for x in cand))

        # Check if adding w still fits in <=2 lines of <=42 chars
        fits = cand_len <= max_group_chars
        if fits and cand_len > max_chars_per_line:
            lines = _wrap_two_lines(cand, max_chars_per_line)
            if len(lines) > max_lines or any(len(" ".join(ln_w["display"] for ln_w in ln)) > max_chars_per_line for ln in lines):
                fits = False

        if cur and not fits:
            groups_raw.append(cur)
            cur = [w]
        else:
            cur = cand

        # Break cleanly at sentence end, long pause (>= 0.25s), or clause end if >= 28 chars
        pause_after = (
            aligned_words[i + 1]["start"] - w["end"] if i + 1 < len(aligned_words) else 1.0
        )
        cur_len = len(" ".join(x["display"] for x in cur))
        if w["sentence_end"] or pause_after >= 0.28 or (w["clause_end"] and cur_len >= 24):
            groups_raw.append(cur)
            cur = []

    if cur:
        groups_raw.append(cur)

    groups_out: list[dict[str, Any]] = []
    for idx, g_words in enumerate(groups_raw):
        lines = _wrap_two_lines(g_words, max_chars_per_line)
        start = round(g_words[0]["start"], 3)
        end = round(g_words[-1]["end"], 3)
        # Extend slightly up to next group start (max +0.18s) without overlapping
        if idx + 1 < len(groups_raw):
            next_start = groups_raw[idx + 1][0]["start"]
            end = round(min(next_start - 0.02, end + 0.14), 3)
        else:
            end = round(end + 0.25, 3)
        if end <= start + 0.15:
            end = round(start + 0.2, 3)
        groups_out.append(
            {
                "id": f"cap-g{idx + 1:03d}",
                "start": start,
                "end": end,
                "duration": round(end - start, 3),
                "lines": lines,
                "words": g_words,
                "text": "\n".join(" ".join(w["display"] for w in ln) for ln in lines),
            }
        )
    return groups_out


def build_vertical_caption_groups(
    aligned_words: list[dict[str, Any]],
    words_per_cue: int = 2,
) -> list[dict[str, Any]]:
    """Group aligned words into punchy 1-3 word cues for vertical Shorts/Reels/TikTok."""
    if not aligned_words:
        return []
    step = max(1, min(3, int(words_per_cue)))
    groups_raw: list[list[dict[str, Any]]] = []
    for i in range(0, len(aligned_words), step):
        groups_raw.append(aligned_words[i : i + step])

    groups_out: list[dict[str, Any]] = []
    for idx, g_words in enumerate(groups_raw):
        start = round(g_words[0]["start"], 3)
        end = round(g_words[-1]["end"], 3)
        if idx + 1 < len(groups_raw):
            next_start = groups_raw[idx + 1][0]["start"]
            end = round(min(next_start - 0.02, end + 0.12), 3)
        else:
            end = round(end + 0.25, 3)
        if end <= start + 0.12:
            end = round(start + 0.18, 3)
        groups_out.append(
            {
                "id": f"cap-g{idx + 1:03d}",
                "start": start,
                "end": end,
                "duration": round(end - start, 3),
                "lines": [g_words],
                "words": g_words,
                "text": " ".join(w["display"] for w in g_words),
            }
        )
    return groups_out


def format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def export_film_srt(
    slug: str,
    chapter_caption_tracks: list[tuple[float, list[dict[str, Any]]]],
    out_path: Path,
) -> Path:
    """Write YouTube-ready captions.srt across all chapters."""
    lines: list[str] = []
    counter = 1
    for ch_offset, groups in chapter_caption_tracks:
        for g in groups:
            s = format_srt_time(ch_offset + g["start"])
            e = format_srt_time(ch_offset + g["end"])
            lines.append(str(counter))
            lines.append(f"{s} --> {e}")
            lines.append(g["text"])
            lines.append("")
            counter += 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def _ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{cs:02d}"


def write_shorts_ass(
    words_in_clip: list[dict[str, Any]],
    clip_start_sec: float,
    out_ass: Path,
    words_per_cue: int = 2,
) -> None:
    """Generate centered bold sans-serif 1-3 word pop ASS captions for vertical Shorts."""
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: ShortPop,Arial,88,&H00D7EEF7,&H0060A7D9,&H00181E24,&H80000000,"
        "-1,0,0,0,100,100,1,0,1,7,2,5,60,60,0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    step = max(1, min(3, words_per_cue))
    for i in range(0, len(words_in_clip), step):
        chunk = words_in_clip[i : i + step]
        st = max(0.0, chunk[0]["start"] - clip_start_sec)
        en = max(st + 0.25, chunk[-1]["end"] - clip_start_sec)
        txt = " ".join(w["display"].upper() for w in chunk)
        # Word-pop scale animation + crisp centered display
        anim = r"{\an5\pos(540,1220)\fscx84\fscy84\t(0,85,\fscx108\fscy108)\t(85,170,\fscx100\fscy100)}" + txt
        events.append(f"Dialogue: 0,{_ass_time(st)},{_ass_time(en)},ShortPop,,0,0,0,,{anim}")

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def get_script_chapter_bodies(script_path: Path) -> dict[str, str]:
    """Return { 'ch01': raw_body, ... } from script.md."""
    if not script_path.exists():
        return {}
    return {cid: body for cid, _, body in parse_script_chapters(script_path)}
