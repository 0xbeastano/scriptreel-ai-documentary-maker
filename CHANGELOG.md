# Changelog

All notable changes to ScriptReel are documented in this file.

## [1.0.0] - 2026-12-13

### Added
- **ScriptReel CLI (`engine/run.py`)**: End-to-end documentary and short-video pipeline from `script.md` and `shots.json`.
- **Environment & Quickstart Commands**: `doctor` (checks dependencies, models, `.env`, and runs a 2s test render), `init --film <slug>`, and `demo`.
- **Local Voice & Word Alignment (`voice`, `check`)**: Free offline Kokoro TTS (`kokoro-onnx`), Whisper word-level alignment, `[CHECK]` tag stripping, phonetic `pronunciations`, and automatic anchor timing.
- **Gemini Artwork & Depth (`images`, `focus`, `cutout`)**: Style-locked `16:9` text-free generation with `--batch` (50% discount) cost estimation, `gemini-2.5-flash` focal-point extraction, and `parallax` background removal.
- **Motion Graphics & Maps (`build`)**: 3–4s pause-aligned camera beats, paper transitions, ambient motion layers, Natural Earth SVG map projection with animated routes/pins, HTML title/quote cards, burned-in captions, and `captions.srt` export.
- **Vertical Video (`--format vertical` & `shorts`)**: Native `1080x1920` builds/drafts/renders with bold pop captions for YouTube Shorts, Reels, and TikTok, plus automated highlight slicing.
- **Storyboards (`storyboard`)**: Per-chapter PNG contact sheets and multi-page `storyboard.pdf` with key frames, shot IDs, timestamps, and caption lines.
- **Trailer Generator (`trailer`)**: Automated `720p` trailer MP4 (`<9 MB`) and looping highlight GIF (`<8 MB`).
- **One-Command Setup & Agent Prompts**: `setup.ps1`, `setup.sh`, `AGENTS.md`, `prompts/` (`film-kit.md`, `autopilot.md`, `fix.md`), and GitHub Pages site under `docs/`.
