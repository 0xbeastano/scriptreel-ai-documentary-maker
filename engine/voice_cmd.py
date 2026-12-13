"""`voice` step: strip [CHECK] tags -> script-voice.md, Kokoro TTS per chapter, Whisper word timings."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

from .common import film_dir, load_shots, probe_duration, run_hyperframes


def clean_narration_text(raw: str, pronunciations: dict[str, str] | None = None) -> str:
    """Strip [CHECK] tags, markdown emphasis, and stage notes from chapter prose."""
    lines: list[str] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s == "---":
            continue
        # Skip metadata / word count lines
        if re.match(r"^\*?Word count:", s, flags=re.IGNORECASE):
            continue
        # Skip standalone stage notes like *(visual beat...)*
        if re.match(r"^\*\([^)]+\)\*$", s):
            continue
        # Remove [CHECK] tags
        s = re.sub(r"\s*\[CHECK\]", "", s, flags=re.IGNORECASE)
        # Remove inline stage notes *(...)*
        s = re.sub(r"\s*\*\([^)]+\)\*", "", s)
        # Strip markdown bold/italic markers while keeping words
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"\*([^*]+)\*", r"\1", s)
        s = re.sub(r"\s{2,}", " ", s).strip()
        if s:
            lines.append(s)

    text = "\n\n".join(lines)
    if pronunciations:
        for src, repl in pronunciations.items():
            text = re.sub(rf"\b{re.escape(src)}\b", repl, text)
    return text


def parse_script_chapters(script_path: Path) -> list[tuple[str, str, str]]:
    """Split script.md into [(ch_id, heading_title, body_text), ...]."""
    raw = script_path.read_text(encoding="utf-8")
    matches = list(re.finditer(r"^##\s+Chapter\s+(\d+)\s*:\s*(.+)$", raw, flags=re.MULTILINE))
    if not matches:
        raise ValueError(f"No '## Chapter N: Title' headings found in {script_path}")

    chapters: list[tuple[str, str, str]] = []
    for i, m in enumerate(matches):
        num = int(m.group(1))
        title = m.group(2).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        body = raw[start:end].strip()
        chapters.append((f"ch{num:02d}", title, body))
    return chapters


def run_voice(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    redo: bool = False,
) -> int:
    fdir = film_dir(slug, config)
    script_path = fdir / "script.md"
    if not script_path.exists():
        raise FileNotFoundError(f"script.md not found: {script_path}")

    pronunciations: dict[str, str] = {}
    shots_path = fdir / "shots.json"
    if shots_path.exists():
        shots_data = load_shots(slug, config)
        pronunciations = shots_data.get("pronunciations") or {}

    chapters = parse_script_chapters(script_path)
    voice_md_lines = [
        f"# Voice Narration Script — {slug}",
        "",
        "Clean narration copy stripped of [CHECK] tags, markdown emphasis, and stage notes.",
        "",
    ]
    cleaned_map: dict[str, tuple[str, str]] = {}
    for cid, title, body in chapters:
        cleaned = clean_narration_text(body, pronunciations)
        cleaned_map[cid] = (title, cleaned)
        voice_md_lines.append(f"## Chapter {int(cid[2:])}: {title}")
        voice_md_lines.append("")
        voice_md_lines.append(cleaned)
        voice_md_lines.append("")

    voice_md_path = fdir / "script-voice.md"
    voice_md_path.write_text("\n".join(voice_md_lines), encoding="utf-8")
    print(f"Wrote clean narration script: {voice_md_path}")

    audio_dir = fdir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    voice_name = str(config["audio"].get("voice", "bm_george"))
    voice_speed = str(config["audio"].get("voice_speed", 1.0))
    whisper_model = str(config["audio"].get("whisper_model", "small.en"))

    for cid, (title, cleaned) in cleaned_map.items():
        if chapter_filter and cid != chapter_filter:
            continue
        wav_path = audio_dir / f"{cid}.wav"
        json_path = audio_dir / f"{cid}.json"

        if not wav_path.exists() or redo:
            print(f"[{cid}] Generating TTS ({voice_name}, speed={voice_speed})...")
            with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
                tf.write(cleaned)
                tmp_txt = Path(tf.name)
            try:
                res = run_hyperframes(
                    ["tts", str(tmp_txt), "--voice", voice_name, "--speed", voice_speed, "--output", str(wav_path)],
                    config,
                    cwd=fdir,
                )
                if res.returncode != 0:
                    print(f"[{cid}] ERROR: TTS failed with exit code {res.returncode}")
                    return res.returncode
            finally:
                tmp_txt.unlink(missing_ok=True)
        else:
            print(f"[{cid}] Audio exists, skipping TTS: {wav_path.name}")

        if not json_path.exists() or redo:
            transcript_default = audio_dir / "transcript.json"
            if transcript_default.exists():
                transcript_default.unlink()
            print(f"[{cid}] Transcribing with Whisper ({whisper_model})...")
            res = run_hyperframes(
                ["transcribe", str(wav_path), "--engine", "whisper", "--model", whisper_model, "--json"],
                config,
                cwd=fdir,
            )
            if res.returncode != 0:
                print(f"[{cid}] ERROR: Transcribe failed with exit code {res.returncode}")
                return res.returncode
            if not json_path.exists() and transcript_default.exists():
                transcript_default.replace(json_path)
            if not json_path.exists():
                print(f"[{cid}] ERROR: Expected transcript not found at {json_path}")
                return 1
        else:
            print(f"[{cid}] Transcript exists, skipping Whisper: {json_path.name}")

        dur = probe_duration(wav_path, config)
        print(f"[{cid}] {title} -> {dur:.2f}s ({wav_path.name})")

    return 0
