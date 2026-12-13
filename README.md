# ScriptReel: AI Documentary Maker

Turn a historical script (`script.md`) and shot list (`shots.json`) into a finished **1080p animated documentary** — with local AI voiceover, word-level timing, Ken Burns beats, animated maps, burned-in captions, YouTube chapters, and vertical Shorts — without hand-coding HTML.

> **Demo Preview Placeholder:**
> `[ Place a short 10-second preview GIF of your rendered demo film here (docs/demo-preview.gif) ]`

---

## What It Does

1. **Local Voice & Word Timing (`voice`):** Strips `[CHECK]` tags and stage notes from `script.md`, generates narration per chapter with **Kokoro TTS** (`bm_george`), and runs **Whisper** (`small.en`) for word-level timestamps.
2. **Automatic Shot Timing & Validation (`check`):** Matches each shot's 3–6 word `anchor` against Whisper timestamps (no manual timestamps needed) and flags missing assets, short/long shots, or long gaps without a map/quote interrupt.
3. **Consistent AI Art & Depth (`images`, `focus`, `cutout`):** Generates `16:9` text-free illustrations via Gemini (supports **Batch API** for 50% lower cost), extracts focal points with `gemini-2.5-flash`, and cuts out foreground layers for `parallax` shots.
4. **Pause-Aligned Motion & Maps (`build`):** Splits long shots into 3–4s pause-aligned camera beats, animates Natural Earth SVG maps with pins and drawn routes, renders HTML title/quote/date cards, burns in script-aligned captions + exports `captions.srt`, and optionally ducks background music under speech.
5. **Fast Drafts, 1080p Final & Shorts (`draft`, `render`, `shorts`):** Renders `720p` chapter drafts for review, renders `1080p` chapters, joins them with `0.5s` crossfades into `final.mp4`, prints YouTube chapter timestamps, and cuts up to 3 vertical `1080x1920` Shorts.

---

## Requirements

Install these tools before running setup:

| Tool | Minimum Version | Where to Get It |
| --- | --- | --- |
| **Node.js** | `22+` | [nodejs.org](https://nodejs.org/en/download) (`winget install OpenJS.NodeJS.LTS` / `brew install node@22`) |
| **Python** | `3.11+` | [python.org](https://www.python.org/downloads/) (`winget install Python.Python.3.12` / `brew install python@3.12`) |
| **FFmpeg & FFprobe** | any modern build | [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) / [ffmpeg.org](https://ffmpeg.org/download.html) (`winget install Gyan.FFmpeg` / `brew install ffmpeg`) |
| **Git LFS** | any modern build | [git-lfs.com](https://git-lfs.com/) (`winget install GitHub.GitLFS` / `brew install git-lfs`) |
| **Gemini API Key** | optional for demo, required for `images` & `focus` | [Google AI Studio](https://aistudio.google.com/apikey) |

---

## Quickstart

### 1. Clone the repository

```bash
git clone https://github.com/0xbeastano/scriptreel-ai-documentary-maker.git
cd scriptreel-ai-documentary-maker
```

### 2. Run one-command setup

**Windows (PowerShell):**

```powershell
.\setup.ps1
```

**macOS / Linux:**

```bash
chmod +x setup.sh
./setup.sh
```

Setup checks your system tools, creates `.venv`, installs Python + Node dependencies, installs HyperFrames skills, downloads the local Kokoro and Whisper models, copies `.env.example` to `.env`, and runs `doctor`.

### 3. Add your Gemini API key

Open `.env` in the repository root and paste your key from [Google AI Studio](https://aistudio.google.com/apikey):

```text
GEMINI_API_KEY=your_api_key_here
```

*(Optional: you can skip this step if you just want to test `demo` with animated paper placeholders, local voiceover, maps, and quote cards.)*

### 4. Run the 40-second demo film

**Windows:**

```powershell
.venv\Scripts\python.exe engine/run.py demo
```

**macOS / Linux:**

```bash
.venv/bin/python engine/run.py demo
```

When finished, watch `videos/demo-film/renders/ch01-engine-draft.mp4`.

---

## Making Your Own Film in 5 Steps

1. **Set up your style (first time only):**
   Copy `examples/style-example/style.md` to `style/style.md`, customize it if desired, and optionally create `style/style-bible.png` (see [examples/style-example/README.md](examples/style-example/README.md)).

2. **Scaffold your film folder:**
   ```bash
   python engine/run.py init --film my-episode
   ```
   Edit `videos/my-episode/script.md`, `sources.md`, and `shots.json` (or use `prompts/film-kit.md` with your AI coding agent). See [engine/SCHEMA.md](engine/SCHEMA.md) for every field in `shots.json`.

3. **Generate voice & check timings:**
   ```bash
   python engine/run.py voice --film my-episode
   python engine/run.py check --film my-episode
   ```

4. **Generate artwork, focal points & parallax cutouts:**
   ```bash
   python engine/run.py images --film my-episode --batch
   python engine/run.py focus --film my-episode
   python engine/run.py cutout --film my-episode
   ```

5. **Build, review a 720p draft, then render 1080p + Shorts:**
   ```bash
   python engine/run.py build --film my-episode
   python engine/run.py draft --film my-episode --chapter ch01
   python engine/run.py render --film my-episode
   python engine/run.py shorts --film my-episode
   ```

*(All outputs under `videos/` are gitignored.)*

---

## Every Command

Run from the repository root using your `.venv` Python:

```bash
python engine/run.py <command> [--film <slug>] [options]
```

| Command | Description |
| --- | --- |
| `doctor` | Checks Python, Node, FFmpeg, Git LFS, HyperFrames, Kokoro, Whisper, `GEMINI_API_KEY`, and runs a 2-second test render. |
| `init --film <slug>` | Scaffolds `videos/<slug>/` with starter `script.md`, `sources.md`, `shots.json`, and output folders. |
| `demo` | Copies `examples/demo-film/` to `videos/demo-film/` and builds + drafts the demo film end to end. |
| `voice` | Strips `[CHECK]` tags into `script-voice.md`, runs Kokoro TTS per chapter (`audio/chNN.wav`), and Whisper (`audio/chNN.json`). |
| `check` | Validates `shots.json`, checks missing images/audio, matches Whisper anchors, flags `<5s` / `>18s` shots, and checks `>75s` pattern-interrupt gaps. |
| `images` | Generates **missing** 16:9 text-free images via Gemini (`flash` or `pro`). Prints cost estimate and asks `y/n`. |
| `focus` | Calls `gemini-2.5-flash` once per new image to cache 3–5 focal points in `images/focus.json`. |
| `cutout` | Runs `hyperframes remove-background` on `parallax` shots into `images/cutouts/<shot-id>-fg.png`. |
| `build` | Generates HyperFrames chapter HTML (`chapters/chNN/`), captions, `captions.srt`, and optional music/SFX mix. |
| `draft` | Renders `720p` (`1280x720`) fast drafts (`renders/chNN-engine-draft.mp4`). |
| `render` | Renders `1080p` (`1920x1080`) chapters (`renders/chNN.mp4`), joins into `final.mp4` with `0.5s` crossfades, and prints YouTube chapter timestamps. |
| `shorts` | Cuts up to 3 vertical `1080x1920` clips with top hook card and bold pop captions into `shorts/short-01.mp4` … `short-03.mp4`. |
| `all` | Runs `check -> images -> focus -> voice -> cutout -> build -> render` in sequence. |

### Flags
- `--film <slug>`: Target folder under `videos/<slug>/` (required for everything except `doctor` and `demo`).
- `--chapter ch01`: Run `check`, `images`, `focus`, `voice`, `cutout`, `build`, `draft`, or `render` on a single chapter.
- `--redo <shot-id>` (for `images` / `focus`) or `--redo 1` (for `voice` / `cutout`): Force regeneration.
- `--batch`: Use the Gemini Batch API (`batchGenerateContent`) on `images` for ~50% lower API cost.
- `--yes` / `-y`: Skip the `y/n` confirmation prompt on `images`.
- `--force`: Overwrite existing starter files when running `init`.
- `--config <path>`: Point to a custom `config.yaml`.

---

## `engine/config.yaml` Options

| Section | Key Settings | Defaults |
| --- | --- | --- |
| `video` | `width`, `height`, `draft_width`, `draft_height`, `fps`, `crossfade_length`, `title_card_length`, `auto_chapter_title_overlay`, `render_quality`, `draft_quality`, `shot_duration_min`, `shot_duration_max` | `1920x1080`, `1280x720`, `30fps`, `0.5s` crossfade, `5s–18s` shot range |
| `beats` | `enabled`, `beat_min`, `beat_max`, `beat_blend`, `ambient.enabled`, `ambient.default_layers` | Enabled, `3.0–4.0s` beats, `0.2s` blend, `["mist", "dust"]` |
| `focus` | `enabled`, `model` | Enabled, `gemini-2.5-flash` |
| `transitions` | `enabled`, `duration`, `styles` | Enabled, `0.5s`, `["paper_slide", "torn_reveal", "layer_wipe"]` |
| `hooks` | `cold_open.enabled`, `cold_open.duration`, `chapter_teasers.enabled`, `pattern_interrupt_max_sec` | `4.0s` cold open, `1.5s` chapter teasers, `75.0s` max gap |
| `captions` | `burned_in`, `export_srt`, `max_lines`, `max_chars_per_line`, `highlight_color`, `text_color`, `shorts_words_per_cue` | Burned-in + SRT, `2` lines × `42` chars, `2` words/cue for Shorts |
| `audio` | `voice`, `voice_speed`, `whisper_model` | `bm_george`, `1.0`, `small.en` |
| `audio_mix` | `enabled`, `music_dir`, `sfx_dir`, `music_db`, `duck_pause_db`, `fade_seconds`, `default_sfx_volume` | Off by default (`false`); `-24 dB` under speech, `-14 dB` in pauses |
| `images` | `default_model`, `aspect_ratio`, `image_size`, `models`, `pricing_usd` | `flash`, `16:9`, `2K` |
| `paths` | `style_md`, `style_bible`, `library_dir`, `videos_dir`, `templates_dir` | `style/style.md` (falls back to `examples/style-example/style.md`) |
| `map` | `base_svg`, `width`, `height`, `lon_min`, `lon_max`, `lat_min`, `lat_max` | `library/maps/map-north-sea-europe.svg` |
| `toolchain` | `node`, `ffmpeg`, `ffprobe`, `hyperframes_cli`, `python`, `whisper` | `auto` cross-platform detection |

---

## Estimated Image Generation Cost

`images` prints an exact estimate before generating anything and asks for confirmation (`--batch` cuts image prices roughly in half).

| Alias | Model ID (`config.yaml`) | Standard (per 2K image) | Batch API (`--batch`) | Best Used For |
| --- | --- | --- | --- | --- |
| `flash` | `gemini-nano-banana-2.1` | ~$0.050 | ~$0.025 | Default narration beats |
| `pro` | `gemini-3-pro-image` | ~$0.134 | ~$0.067 | Hero establishing shots & `parallax` layers |

> **Note:** Prices above are approximate estimates stored in `engine/config.yaml` (`images.pricing_usd`) for pre-flight budgeting. Always check [current Google Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) before large runs.

---

## Troubleshooting

- **`doctor` shows `GEMINI_API_KEY` FAIL:** Copy `.env.example` to `.env` in the repo root and add `GEMINI_API_KEY=...`.
- **Windows PowerShell blocks `npm` or `npx` (`UnauthorizedAccess`):** Run `.\setup.ps1` (which uses `npm.cmd` and `node` directly) and invoke the engine via `.venv\Scripts\python.exe engine/run.py ...`.
- **macOS/Linux `whisper-cli` missing:** On macOS run `brew install whisper-cpp`. On Linux install `build-essential cmake` and re-run `./setup.sh` so HyperFrames can compile `whisper.cpp`, or place `whisper-cli` on `PATH`.
- **Anchor not found (`check` / `build`):** Whisper transcribed a proper noun or number slightly differently (check `videos/<slug>/audio/chNN.json`). Update the shot's `anchor` in `shots.json` to match 3–6 words present in the transcript, or add a phonetic mapping in `shots.json` -> `pronunciations` and re-run `voice --redo 1`.
- **Shot `<5s` or `>18s`:** Adjust the next shot's `anchor` earlier or later in `shots.json`, or split a long beat into two shots.
- **Pattern interrupt warning (`>75s`):** Convert a mid-chapter shot into a `map` or `quote_card` in `shots.json`.
- **Map pin/route error:** Every route's `from` and `to` must match a `name` in that shot's `map.pins` list (or supply `from_lat`/`from_lon`/`to_lat`/`to_lon`).

---

## License & Credits

- **License:** [MIT](LICENSE)
- **Credits & Third-Party Licenses:** See [NOTICE](NOTICE) (HyperFrames, Kokoro, Whisper, Natural Earth, and workflow inspiration from `@scalewithluv`'s guide).
