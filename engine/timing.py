"""Whisper word-timing anchor matcher for automatic shot timing."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


@dataclass
class AnchorMatch:
    shot_id: str
    anchor: str
    found: bool
    start: float
    confidence: float
    matched_text: str


@dataclass
class TimedShot:
    shot: dict[str, Any]
    start: float
    end: float
    duration: float
    match: AnchorMatch


def normalize_token(text: str) -> str:
    """Lowercase, fold unicode ligatures/accents (e.g. Æ -> ae), strip punctuation."""
    t = text.replace("Æ", "ae").replace("æ", "ae").replace("Ø", "o").replace("ø", "o")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = t.lower().replace("'", "").replace("’", "")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


_NUM_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_NUM_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}


def _collapse_number_words(tokens: list[str]) -> list[str]:
    """Convert simple English number-word spans (e.g. 'three hundred and fifty') to digits."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in _NUM_UNITS or t in _NUM_TENS:
            total = 0
            cur = 0
            j = i
            consumed = False
            while j < len(tokens):
                w = tokens[j]
                if w in _NUM_UNITS:
                    cur += _NUM_UNITS[w]
                    consumed = True
                elif w in _NUM_TENS:
                    cur += _NUM_TENS[w]
                    consumed = True
                elif w == "hundred" and consumed:
                    cur = (cur or 1) * 100
                elif w == "thousand" and consumed:
                    total += (cur or 1) * 1000
                    cur = 0
                elif w == "and" and consumed and j + 1 < len(tokens) and (
                    tokens[j + 1] in _NUM_UNITS or tokens[j + 1] in _NUM_TENS
                ):
                    pass
                else:
                    break
                j += 1
            val = total + cur
            if val > 0:
                out.append(str(val))
                i = j
                continue
        out.append(t)
        i += 1
    return out


def tokenize_phrase(phrase: str) -> list[str]:
    norm = normalize_token(phrase)
    toks = [tok for tok in norm.split() if tok]
    return _collapse_number_words(toks)


def load_whisper_words(json_path: Path) -> list[dict[str, Any]]:
    """Load Whisper JSON output ([{text, start, end, id}]) and expand sub-tokens."""
    with json_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    if isinstance(raw, dict) and "words" in raw:
        raw = raw["words"]
    words: list[dict[str, Any]] = []
    for item in raw:
        text = str(item.get("text", "")).strip()
        start = float(item.get("start", 0.0))
        end = float(item.get("end", start))
        parts = tokenize_phrase(text)
        if not parts:
            continue
        if len(parts) == 1:
            words.append({"norm": parts[0], "raw": text, "start": start, "end": end})
        else:
            step = (end - start) / len(parts)
            for i, p in enumerate(parts):
                words.append(
                    {
                        "norm": p,
                        "raw": text,
                        "start": start + i * step,
                        "end": start + (i + 1) * step,
                    }
                )
    return words


def _score_window(anchor_tokens: list[str], win_tokens: list[str]) -> float:
    if not anchor_tokens or not win_tokens:
        return 0.0
    if anchor_tokens == win_tokens:
        return 1.0
    a_str = " ".join(anchor_tokens)
    w_str = " ".join(win_tokens)
    if a_str == w_str:
        return 1.0
    str_ratio = SequenceMatcher(None, a_str, w_str).ratio()
    tok_ratios = [
        SequenceMatcher(None, a, b).ratio() for a, b in zip(anchor_tokens, win_tokens)
    ]
    avg_tok = sum(tok_ratios) / len(tok_ratios)
    return 0.55 * str_ratio + 0.45 * avg_tok


def find_anchor_in_words(
    anchor: str,
    words: list[dict[str, Any]],
    min_index: int = 0,
    min_score: float = 0.72,
) -> tuple[int, float, str]:
    """Find best matching window for `anchor` starting at or after `min_index`."""
    a_tokens = tokenize_phrase(anchor)
    if not a_tokens or not words:
        return -1, 0.0, ""

    n = len(a_tokens)
    best_idx = -1
    best_score = 0.0
    best_raw = ""

    # Search forward from min_index; prefer earliest high match so repeated phrases match in order
    for idx in range(max(0, min_index), len(words)):
        for win_len in (n, max(1, n - 1), n + 1):
            if idx + win_len > len(words):
                continue
            win_toks = [words[j]["norm"] for j in range(idx, idx + win_len)]
            score = _score_window(a_tokens, win_toks)
            # Small bonus for exact length match
            if win_len == n:
                score = min(1.0, score + 0.02)
            if score > best_score:
                best_score = score
                best_idx = idx
                best_raw = " ".join(words[j]["raw"] for j in range(idx, idx + win_len))
        # Early exit on near-exact match
        if best_score >= 0.96:
            break

    if best_score >= min_score and best_idx >= 0:
        return best_idx, best_score, best_raw
    return -1, best_score, best_raw


def compute_chapter_timings(
    shots: list[dict[str, Any]],
    words: list[dict[str, Any]],
    audio_duration: float,
) -> list[TimedShot]:
    """Resolve shot start/end/duration from Whisper word timings using shot anchors."""
    matches: list[AnchorMatch] = []
    matched_indices: list[int] = []
    cursor = 0

    for i, shot in enumerate(shots):
        sid = shot["id"]
        anchor = shot.get("anchor", "").strip()
        if i == 0 and not anchor:
            matches.append(
                AnchorMatch(shot_id=sid, anchor=anchor, found=True, start=0.0, confidence=1.0, matched_text="")
            )
            matched_indices.append(0)
            continue

        idx, score, raw = find_anchor_in_words(anchor, words, min_index=cursor)
        if idx < 0 and cursor > 0:
            # Fallback: search entire chapter in case of out-of-order minor drift
            idx_all, score_all, raw_all = find_anchor_in_words(anchor, words, min_index=0)
            if idx_all >= 0:
                idx, score, raw = idx_all, score_all, raw_all

        if idx >= 0:
            start_sec = 0.0 if i == 0 else round(words[idx]["start"], 2)
            matches.append(
                AnchorMatch(
                    shot_id=sid,
                    anchor=anchor,
                    found=True,
                    start=start_sec,
                    confidence=round(score, 3),
                    matched_text=raw,
                )
            )
            matched_indices.append(idx)
            cursor = idx + 1
        else:
            # Fallback estimate if anchor not found
            est = 0.0 if i == 0 else round((audio_duration / max(1, len(shots))) * i, 2)
            matches.append(
                AnchorMatch(
                    shot_id=sid,
                    anchor=anchor,
                    found=False,
                    start=est,
                    confidence=round(score, 3),
                    matched_text=raw,
                )
            )
            matched_indices.append(-1)

    # Ensure monotonic start times
    for i in range(1, len(matches)):
        if matches[i].start <= matches[i - 1].start:
            matches[i].start = round(matches[i - 1].start + 0.5, 2)

    total_dur = round(max(audio_duration, (words[-1]["end"] if words else 0.0)) + 0.3, 2)
    # Round to clean 0.01s, ensuring chapter length covers full narration cleanly
    total_dur = max(total_dur, round(audio_duration, 2))

    timed: list[TimedShot] = []
    for i, shot in enumerate(shots):
        start = matches[i].start
        end = matches[i + 1].start if i + 1 < len(shots) else total_dur
        dur = round(max(0.5, end - start), 2)
        timed.append(TimedShot(shot=shot, start=start, end=end, duration=dur, match=matches[i]))
    return timed
