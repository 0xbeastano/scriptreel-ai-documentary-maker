# ScriptReel Engine

Turn a script (`script.md`) and shot list (`shots.json`) into a finished documentary, YouTube Short, or Reel using HyperFrames, Kokoro TTS, Whisper, and Gemini — with zero manual HTML editing.

---

## Setup

1. **API Key (`.env` only):**
   Copy `.env.example` to `.env` in the repository root and set your key:
   ```text
   GEMINI_API_KEY=your_api_key_here
   ```
   `.env` is gitignored. Never paste keys into code or `shots.json`.
2. **Cross-Platform Toolchain:**
   The engine reads `engine/config.yaml` and automatically resolves:
   - Python `.venv/Scripts/python.exe` (Windows) or `.venv/bin/python` (macOS/Linux) for `kokoro-onnx`
   - `.tools/whisper/` or system `whisper-cli` for word-level transcription
   - `node_modules/hyperframes/bin/hyperframes.mjs` (or `.agents/skills/hyperframes`) for HyperFrames CLI
   - `ffmpeg` / `ffprobe` on `PATH`
3. **Optional Audio Library:**
   Drop royalty-free background music into `audio-library/music/` and sound effects into `audio-library/sfx/`, then set `audio_mix.enabled: true` in `engine/config.yaml`.
4. **Dependencies:** Installed into `.venv` via `pip install -r requirements.txt` and `npm install` (run `setup.ps1` on Windows or `setup.sh` on macOS/Linux).

---

## Commands

Run everything from the repository root:

```powershell
python engine/run.py <step> --film <slug> [options]
```

| Command | What it does |
| --- | --- |
| `doctor` | Checks all system dependencies, models, `GEMINI_API_KEY`, and runs a 2-second test render. |
| `init --film <slug>` | Scaffolds `videos/<slug>/` with starter `script.md`, `sources.md`, and `shots.json`. |
| `demo` | Copies `examples/demo-film/` to `videos/demo-film/` and runs the pipeline through a 720p draft. |
| `check` | Validates `shots.json` against `SCHEMA.md`, lists missing images/audio, checks Whisper anchor matches, flags shots `<5s` or `>18s`, unknown templates, and >75s gaps without a `map`/`quote_card`/`title_card`. |
| `images` | Generates **only missing** images via Gemini (`flash` = `gemini-nano-banana-2.1`, `pro` = `gemini-3-pro-image`) with `style.md` + `style-bible.png`. Prints cost estimate and asks `y/n`. |
| `images --batch` | Same as `images`, using the Gemini Batch API (`batchGenerateContent`) for ~50% lower cost. |
| `images --redo <shot-id>` | Regenerates one specific shot image even if it already exists. |
| `focus` | Uses `gemini-2.5-flash` once per new image to extract 3–5 focal points into `images/focus.json` (cached; never re-runs existing entries). Beats frame toward these points. |
| `voice` | Strips `[CHECK]` tags and stage notes from `script.md` into `script-voice.md`, runs Kokoro (`bm_george`) per chapter into `audio/chNN.wav`, and Whisper into `audio/chNN.json`. |
| `cutout` | Runs `hyperframes remove-background` on all `parallax` shots whose source images exist, saving `<shot-id>-fg.png` into `images/cutouts/`. |
| `build` | Generates HyperFrames chapter HTML (`chapters/chNN/`) from `engine/templates/`: 3–4s pause-aligned beats, paper transitions, cold open, chapter teasers, `script.md`-aligned captions + `captions.srt`, and optional ducked music/SFX. |
| `draft` | Renders chapters at `720p` (`1280x720`) fast draft (`renders/chNN-engine-draft.mp4`). |
| `render` | Renders chapters at `1080p` (`1920x1080`, `renders/chNN.mp4`), concatenates into `final.mp4` with `0.5s` crossfades, and prints YouTube chapter timestamps. |
| `shorts` | Cuts up to 3 vertical `1080x1920` clips from `shorts` timestamps in `shots.json` with bold centered 1–3 word pop captions into `shorts/short-01.mp4` … `short-03.mp4`. |
| `storyboard` | Builds PNG + PDF contact sheets of key frames per chapter with shot ID, timestamp, and caption line (`storyboards/`). |
| `trailer` | Cuts cold open + strongest beats into a `720p` MP4 under `9 MB` (`--seconds`) plus an 8–10s looping GIF under `8 MB`. |
| `all` | Runs `check -> images -> focus -> voice -> cutout -> build -> render`. |

### Useful Flags
- `--chapter ch01`: Run `check`, `images`, `focus`, `voice`, `cutout`, `build`, `draft`, `render`, or `storyboard` on a single chapter.
- `--format vertical`: Build/draft/render in `1080x1920` vertical format (Shorts / Reels / TikTok) with bold pop captions.
- `--seconds 40`: Target duration for `trailer`.
- `--redo <shot-id>` (with `images` / `focus`) or `--redo 1` (with `voice` / `cutout`): Force regeneration.
- `--batch`: Use Gemini Batch API for `images`.
- `--yes` / `-y`: Skip the `y/n` confirmation prompt on `images`.

---

## Config Toggles (`engine/config.yaml`)

Every major engine feature can be switched on/off in `engine/config.yaml`:
- `beats.enabled`, `beats.beat_min` (`3.0`), `beats.beat_max` (`4.0`), `beats.beat_blend` (`0.2`), `beats.ambient.enabled`
- `focus.enabled`
- `transitions.enabled`, `transitions.duration` (`0.5`), `transitions.styles` (`paper_slide`, `torn_reveal`, `layer_wipe`)
- `hooks.cold_open.enabled`, `hooks.chapter_teasers.enabled`, `hooks.pattern_interrupt_max_sec` (`75.0`)
- `captions.burned_in`, `captions.export_srt`
- `audio_mix.enabled` (off by default), `audio_mix.music_db` (`-24.0`), `audio_mix.duck_pause_db` (`-14.0`)
- `vertical.enabled` (`true`), `vertical.width` (`1080`), `vertical.height` (`1920`)
- `storyboard.enabled` (`true`), `storyboard.columns` (`2`), `storyboard.export_pdf` (`true`)
- `trailer.enabled` (`true`), `trailer.default_seconds` (`40`), `trailer.max_mp4_mb` (`9.0`), `trailer.max_gif_mb` (`8.0`)

---

## Make a New Film in 5 Steps

1. **Create the episode folder** `videos/<slug>/` with `script.md` (`## Chapter N: Title` headings) and `shots.json` (see `engine/SCHEMA.md`).
2. **Generate voice & word timings:**
   ```powershell
   python engine/run.py voice --film <slug>
   ```
3. **Check anchors, durations, pattern interrupts & missing images:**
   ```powershell
   python engine/run.py check --film <slug>
   ```
4. **Generate missing images, focal points & parallax cutouts:**
   ```powershell
   python engine/run.py images --film <slug> --batch
   python engine/run.py focus --film <slug>
   python engine/run.py cutout --film <slug>
   ```
5. **Build, review a 720p draft, then render final 1080p + shorts:**
   ```powershell
   python engine/run.py build --film <slug>
   python engine/run.py draft --film <slug> --chapter ch01
   python engine/run.py render --film <slug>
   python engine/run.py shorts --film <slug>
   ```

---

## Fixing Common Errors

- **Anchor not found (`check` / `build`):** Whisper transcribed a proper noun differently (e.g. `Pliny` vs `Plinny`). Adjust the shot's `anchor` in `shots.json` to match 3–6 words present in `audio/chNN.json` (or add a phonetic mapping in `pronunciations` and re-run `voice --redo 1`).
- **Shot `<5s` or `>18s`:** Move the next shot's `anchor` earlier/later in `shots.json`, or split a long shot into two shots.
- **Pattern interrupt warning (`>75s`):** Convert a mid-chapter shot to `map` or `quote_card` in `shots.json`.
- **`GEMINI_API_KEY not found in .env`:** Create `.env` in the repo root (copied from `.env.example`) and add `GEMINI_API_KEY=...`.
- **Unknown template error:** `template` must be one of `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `parallax`, `map`, `title_card`, `quote_card`.
- **Map pin/route error:** Ensure every route's `from` and `to` match a `name` in that shot's `map.pins` list (or supply `from_lat`/`from_lon`/`to_lat`/`to_lon`).
