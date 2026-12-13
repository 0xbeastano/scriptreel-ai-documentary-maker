# ScriptReel: AI Documentary Maker

**Turn a script into a finished documentary, YouTube Short or Reel, with no editing software.**

Turn a script into a finished YouTube documentary, Short, Reel, storyboard, and captioned motion graphics—with no editing software.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/0xbeastano/scriptreel-ai-documentary-maker?style=flat)](https://github.com/0xbeastano/scriptreel-ai-documentary-maker/stargazers)
[![GitHub last commit](https://img.shields.io/github/last-commit/0xbeastano/scriptreel-ai-documentary-maker)](https://github.com/0xbeastano/scriptreel-ai-documentary-maker/commits/main)
[![GitHub release](https://img.shields.io/github/v/release/0xbeastano/scriptreel-ai-documentary-maker?include_prereleases)](https://github.com/0xbeastano/scriptreel-ai-documentary-maker/releases)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Node 22+](https://img.shields.io/badge/Node.js-22%2B-green.svg)](https://nodejs.org/en/download)
[![AI Agents](https://img.shields.io/badge/Works%20with-Antigravity%20%C2%B7%20Claude%20Code%20%C2%B7%20Gemini%20CLI%20%C2%B7%20Codex-6e5494)](#features)

<!-- HERO_VIDEO: upload docs/assets/trailer.mp4 here via the GitHub web editor -->
[![ScriptReel demo trailer looping preview showing animated map routes, layered scenes, and synchronized captions](assets/hero.gif)](https://0xbeastano.github.io/scriptreel-ai-documentary-maker/)

[▶ Watch the full demo](https://0xbeastano.github.io/scriptreel-ai-documentary-maker/)

---

## What you can make

| Output | Preview | What ScriptReel builds |
| --- | --- | --- |
| **Long-form YouTube documentaries (10–20 min)** | <img src="assets/social-preview.png" alt="ScriptReel widescreen 1080p documentary frame with map animation and title card" width="240" /> | Chaptered `1920x1080` MP4 films with `0.5s` crossfades, cold open, chapter teasers, and YouTube chapter timestamps. |
| **YouTube Shorts / Instagram Reels / TikTok** | <img src="assets/vertical-demo.gif" alt="Vertical 1080x1920 looping animation with bold word-highlighted Shorts captions" width="120" /> | Full `1080x1920` vertical renders (`--format vertical`) or auto-cut vertical highlights (`shorts`) with bold pop captions. |
| **Storyboards** | <img src="assets/storyboard-demo.png" alt="ScriptReel storyboard contact sheet showing 4 shot frames, timestamps, and captions" width="240" /> | Printable PNG and PDF contact sheets (`storyboard`) with shot IDs, timestamps, and caption lines per chapter. |
| **Motion graphics** | <img src="docs/assets/poster.png" alt="Animated Natural Earth map showing routes, pins, and parchment title badges" width="240" /> | Animated Natural Earth maps, layered `parallax` cutouts, paper transitions, quote cards, and burned-in captions + `.srt`. |
| **Explainers** | <img src="assets/hero.gif" alt="Animated explainer sequence built from HTML and GSAP timelines" width="240" /> | Educational explainers on any topic (history, science, biography, true crime, or product deep-dives) timed to local voiceover. |

---

## How it works

```mermaid
flowchart LR
  T["Topic"] --> S["script.md"]
  S --> J["shots.json"]
  J --> I["images (Gemini)"]
  S --> V["narration (Kokoro)"]
  V --> W["word timing (Whisper)"]
  I --> B["build (HyperFrames)"]
  W --> B
  B --> O["MP4 + Shorts + captions.srt + storyboard"]
```

---

## Quickstart

Requires **Node.js 22+**, **Python 3.11+**, **FFmpeg**, and **Git LFS**.

```bash
# 1. Clone the repository
git clone https://github.com/0xbeastano/scriptreel-ai-documentary-maker.git && cd scriptreel-ai-documentary-maker

# 2. Run one-command setup (creates .venv, installs HyperFrames, downloads Kokoro & Whisper models)
.\setup.ps1   # Windows PowerShell   (macOS/Linux: chmod +x setup.sh && ./setup.sh)

# 3. Add your Gemini API key in .env (optional for the demo, required for AI images & focus)
# Copy .env.example -> .env and set GEMINI_API_KEY=...

# 4. Build and render the 40-second demo video
.venv\Scripts\python.exe engine/run.py demo   # macOS/Linux: .venv/bin/python engine/run.py demo
```

Watch your rendered draft at `videos/demo-film/renders/ch01-engine-draft.mp4`.

---

## Make your own video in 5 steps

1. **Set your art style (optional):** Copy `examples/style-example/style.md` to `style/style.md` and follow [examples/style-example/README.md](examples/style-example/README.md) to create `style/style-bible.png`.
2. **Generate `script.md`, `sources.md`, and `shots.json`:** Scaffold a folder with `python engine/run.py init --film my-video` and paste [prompts/film-kit.md](prompts/film-kit.md) into your AI agent (see [engine/SCHEMA.md](engine/SCHEMA.md)).
3. **Create voiceover and verify timings:**
   ```bash
   python engine/run.py voice --film my-video
   python engine/run.py check --film my-video
   ```
4. **Generate artwork, focal points, and parallax cutouts:**
   ```bash
   python engine/run.py images --film my-video --batch
   python engine/run.py focus --film my-video
   python engine/run.py cutout --film my-video
   ```
5. **Review storyboard & draft, then render 1080p + Shorts:**
   ```bash
   python engine/run.py build --film my-video
   python engine/run.py storyboard --film my-video
   python engine/run.py draft --film my-video --chapter ch01
   python engine/run.py render --film my-video
   python engine/run.py shorts --film my-video
   ```

---

## Features

- **3–4s motion beats:** Splits long narration shots at natural speech pauses and reframes with Ken Burns moves (`wide`, `push_in`, `pan_left`, `pan_right`, `zoom_out`, `parallax`) so no frame sits still over 4 seconds.
- **Paper transitions & ambient layers:** Adds `paper_slide`, `torn_reveal`, and `layer_wipe` transitions between distinct scenes plus subtle `mist`, `dust`, `shimmer`, or `flicker` motion.
- **Burned-in captions + SRT:** Aligns your exact `script.md` spelling to Whisper word timings for styled burned-in captions and exports a YouTube-ready `captions.srt`.
- **Animated maps from real geographic data:** Projects lat/lon pins and curved routes onto Natural Earth coastline SVGs with automatic camera framing and collision-free labels.
- **Cold open & chapter teasers:** Opens Chapter 1 with a 4-second hook plate and flashes an upcoming preview pill near the end of intermediate chapters.
- **Vertical format (`--format vertical`):** Builds and renders native `1080x1920` videos with bold word-highlighted captions, beats, and transitions for Shorts, Reels, and TikTok.
- **Storyboard contact sheets (`storyboard`):** Exports per-chapter PNG grids and a multi-page `storyboard.pdf` with key frames, shot IDs, timestamps, and caption snippets.
- **Trailer generator (`trailer`):** Cuts your cold open and strongest visual beats into a `720p` MP4 under `9 MB` plus a looping 8–10 second GIF under `8 MB`.
- **Cost estimates & batch images (`--batch`):** Prints a pre-flight Gemini cost estimate with `y/n` confirmation and supports the Gemini Batch API for roughly 50% lower image costs.
- **Focal points (`focus`):** Uses `gemini-2.5-flash` once per new image to cache 3–5 focal coordinates in `focus.json` so Ken Burns moves land on real subjects.
- **Automatic timing:** Uses 3–6 word spoken `anchor` phrases matched against Whisper JSON—never hardcode shot timestamps by hand.

---

## Reference & Details

<details>
<summary><strong>All CLI Commands &amp; Flags</strong></summary>

Run from the repository root with your `.venv` Python (`python engine/run.py <command> [--film <slug>] [options]`):

| Command | What it does |
| --- | --- |
| `doctor` | Checks Python, Node, FFmpeg, Git LFS, HyperFrames, Kokoro, Whisper, `GEMINI_API_KEY`, and runs a 2-second test render. |
| `init --film <slug>` | Scaffolds `videos/<slug>/` with starter `script.md`, `sources.md`, `shots.json`, and output folders. |
| `demo` | Copies `examples/demo-film/` into `videos/demo-film/` and builds + drafts the demo video end to end. |
| `voice` | Strips `[CHECK]` tags into `script-voice.md`, runs Kokoro TTS per chapter (`audio/chNN.wav`), and Whisper (`audio/chNN.json`). |
| `check` | Validates `shots.json`, checks missing assets, matches Whisper anchors, flags `<5s` / `>18s` shots, and checks `>75s` gaps. |
| `images` | Generates missing `16:9` text-free images via Gemini (`flash` or `pro`). Prints cost estimate and asks `y/n`. |
| `focus` | Calls `gemini-2.5-flash` once per new image to cache 3–5 focal points in `images/focus.json`. |
| `cutout` | Runs `hyperframes remove-background` on `parallax` shots into `images/cutouts/<shot-id>-fg.png`. |
| `build` | Generates HyperFrames chapter HTML (`chapters/chNN/` or `chNN-vertical/`), captions, `captions.srt`, and optional music/SFX mix. |
| `draft` | Renders `720p` (`1280x720` or `720x1280`) fast drafts (`renders/chNN-engine-draft.mp4`). |
| `render` | Renders `1080p` (`1920x1080` or `1080x1920`) chapters, joins into `final.mp4` with `0.5s` crossfades, and prints YouTube chapters. |
| `shorts` | Cuts up to 3 vertical `1080x1920` highlight clips with top hook card and pop captions into `shorts/`. |
| `storyboard` | Builds PNG + PDF contact sheets (`videos/<slug>/storyboards/`). |
| `trailer` | Builds a `720p` trailer MP4 under `9 MB` (`--seconds 40`) and a looping GIF under `8 MB`. |
| `all` | Runs `check -> images -> focus -> voice -> cutout -> build -> render`. |

**Flags:** `--film <slug>`, `--chapter ch01`, `--format landscape|vertical`, `--seconds 40`, `--output <path>`, `--gif-output <path>`, `--redo <shot-id|1>`, `--batch`, `--yes` / `-y`, `--force`, `--config <path>`.

</details>

<details>
<summary><strong>engine/config.yaml Options</strong></summary>

| Section | Key Settings | Defaults |
| --- | --- | --- |
| `video` | `width`, `height`, `draft_width`, `draft_height`, `fps`, `crossfade_length`, `title_card_length`, `shot_duration_min`, `shot_duration_max` | `1920x1080`, `1280x720`, `30fps`, `0.5s` crossfade, `5s–18s` range |
| `vertical` | `enabled`, `width`, `height`, `draft_width`, `draft_height`, `caption_font_size`, `caption_bottom_px`, `words_per_cue` | Enabled, `1080x1920`, `720x1280` draft, `2` words/cue |
| `storyboard` | `enabled`, `columns`, `thumb_width`, `thumb_height`, `export_pdf` | Enabled, `2` columns, `640x360`, PDF on |
| `trailer` | `enabled`, `default_seconds`, `gif_seconds`, `max_mp4_mb`, `max_gif_mb` | Enabled, `40s` MP4 (`<9 MB`), `9s` GIF (`<8 MB`) |
| `beats` | `enabled`, `beat_min`, `beat_max`, `beat_blend`, `ambient.enabled`, `ambient.default_layers` | Enabled, `3.0–4.0s`, `0.2s` blend, `["mist", "dust"]` |
| `focus` | `enabled`, `model` | Enabled, `gemini-2.5-flash` |
| `transitions` | `enabled`, `duration`, `styles` | Enabled, `0.5s`, `paper_slide`, `torn_reveal`, `layer_wipe` |
| `hooks` | `cold_open.enabled`, `cold_open.duration`, `chapter_teasers.enabled`, `pattern_interrupt_max_sec` | `4.0s` cold open, `1.5s` teasers, `75.0s` max gap |
| `captions` | `burned_in`, `export_srt`, `max_lines`, `max_chars_per_line`, `highlight_color`, `text_color`, `shorts_words_per_cue` | Burned-in + SRT, `2` lines × `42` chars |
| `audio` | `voice`, `voice_speed`, `whisper_model` | `bm_george`, `1.0`, `small.en` |
| `audio_mix` | `enabled`, `music_dir`, `sfx_dir`, `music_db`, `duck_pause_db`, `fade_seconds`, `default_sfx_volume` | Off by default (`false`) |
| `images` | `default_model`, `aspect_ratio`, `image_size`, `models`, `pricing_usd` | `flash`, `16:9`, `2K` |
| `toolchain` | `node`, `ffmpeg`, `ffprobe`, `hyperframes_cli`, `python`, `whisper` | `auto` cross-platform detection |

</details>

<details>
<summary><strong>Image Model Cost Table</strong></summary>

| Alias | Model ID (`engine/config.yaml`) | Standard (per 2K image) | Batch API (`--batch`) | Best Used For |
| --- | --- | --- | --- | --- |
| `flash` | `gemini-nano-banana-2.1` | ~$0.050 | ~$0.025 | Default narration shots |
| `pro` | `gemini-3-pro-image` | ~$0.134 | ~$0.067 | Hero establishing shots & `parallax` layers |

*Note: Figures above are pre-flight estimates configured in `engine/config.yaml`. Always check current Google Gemini API pricing at [ai.google.dev/gemini-api/docs/pricing](https://ai.google.dev/gemini-api/docs/pricing) before large runs.*

</details>

<details>
<summary><strong>Folder Structure</strong></summary>

```text
scriptreel-ai-documentary-maker/
├── engine/              # Python CLI, config.yaml, SCHEMA.md, and HyperFrames Jinja templates
├── examples/
│   ├── demo-film/       # Ready-to-run 40s sample script, sources, and shots.json
│   └── style-example/   # Starter style guide + instructions for style-bible.png
├── prompts/             # Agent prompts: film-kit.md, autopilot.md, fix.md
├── library/             # Reusable maps, characters, and props (includes Natural Earth map SVG)
├── docs/                # GitHub Pages landing site + guide pages + trailer
├── assets/              # Demo previews (hero.gif, vertical-demo.gif, storyboard-demo.png, social-preview.png)
├── setup.ps1            # Windows one-command installer
└── setup.sh             # macOS & Linux one-command installer
```

</details>

<details>
<summary><strong>Troubleshooting</strong></summary>

- **`doctor` flags `GEMINI_API_KEY`:** Copy `.env.example` to `.env` in the repo root and add `GEMINI_API_KEY=...`.
- **Windows PowerShell blocks `npm` or `npx`:** Run `.\setup.ps1` (which calls `npm.cmd` and `node` directly) and invoke the CLI with `.venv\Scripts\python.exe engine/run.py ...`.
- **macOS/Linux `whisper-cli` missing:** Run `brew install whisper-cpp` on macOS, or install `build-essential cmake` on Linux and re-run `./setup.sh`.
- **Anchor not found (`check` / `build`):** Open `videos/<slug>/audio/chNN.json` to see how Whisper spelled proper nouns or numbers. Adjust `anchor` in `shots.json` or add a phonetic mapping under `pronunciations` and re-run `voice --redo 1`.
- **Shot `<5s` or `>18s`:** Move the next shot's `anchor` earlier/later in `shots.json`, or split a long beat into two shots.
- **Pattern interrupt warning (`>75s`):** Convert a mid-chapter shot to `map` or `quote_card`.

</details>

---

## FAQ

### How do I make AI documentary videos for YouTube?
Run `init --film my-topic`, write `script.md` and `shots.json` (or use `prompts/film-kit.md` with an AI agent), then run `voice`, `check`, `images --batch`, `build`, and `render`. ScriptReel outputs chaptered `1920x1080` MP4 files, a concatenated `final.mp4`, YouTube chapter timestamps, and a `captions.srt` file.

### Can it make YouTube Shorts and Instagram Reels?
Yes, in two ways. You can pass `--format vertical` to `build`, `draft`, and `render` to produce a full `1080x1920` video from any short script with bold pop captions and transitions, or run `shorts --film <slug>` to slice up to 3 vertical highlights out of a finished widescreen documentary.

### Can it generate a storyboard from a script?
Yes. Run `python engine/run.py storyboard --film <slug>` to generate PNG contact sheets per chapter (`chNN-storyboard.png`) and a combined `storyboard.pdf`, each displaying key frames, shot IDs, timestamps, and aligned caption lines.

### Do I need video editing software?
No. Every scene, Ken Burns motion beat, paper transition, map animation, title card, caption track, and audio crossfade is generated from HTML templates and rendered locally with HyperFrames and FFmpeg.

### How much does one video cost?
Voiceover (Kokoro), word timing (Whisper), captions, maps, and rendering are completely free and run locally on your machine. You only pay Gemini API image costs if you generate artwork via `images`: roughly `$0.025` per `flash` image or `$0.067` per `pro` image with `--batch` (for example, a 30-image film is roughly `$0.75–$2.00`, depending on current Google pricing).

### Is the narration voice free?
Yes. ScriptReel uses the open-source Kokoro-82M model (`kokoro-onnx`) locally on your CPU with no subscription, character limit, or cloud TTS bill.

### Which AI agents does it work with?
`AGENTS.md` and the workflow prompts under `prompts/` are built to work cleanly with **Antigravity**, **Claude Code**, **Gemini CLI**, and **Codex**. You can also run every CLI command directly yourself without an agent.

### Can I use my own art style?
Yes. Copy `examples/style-example/style.md` to `style/style.md`, rewrite the style paragraph for your look (woodcut, gouache, 3D diorama, archival ink), and drop your own reference image at `style/style-bible.png`.

---

## Comparison

| Feature | ScriptReel | Manual Editing (Premiere / Resolve) | Paid AI Video SaaS |
| --- | --- | --- | --- |
| **Cost model** | Free open-source engine; pay only raw Gemini image API fees (optional) | Paid license or subscription | Monthly credits + per-minute tiers |
| **Voiceover & timing** | Free offline Kokoro TTS + local Whisper word alignment | Record/buy voiceover and align manually | Hosted TTS inside platform limits |
| **Control & editability** | Open HTML/CSS/GSAP templates + `config.yaml` + `shots.json` | Full timeline control, slow to repeat | Locked to web editor presets |
| **Open source & local** | Yes (MIT, runs locally on your files) | No | No |
| **Multi-format output** | 1080p docs, `1080x1920` Reels/Shorts, `.srt`, storyboards, trailers | Manual re-framing per format | Often upsold by plan |

---

## Roadmap

- Multi-voice dialogue support inside a single chapter script
- Additional Natural Earth regional SVG presets beyond Europe & North Atlantic
- Optional local image backend plugin interface alongside Gemini
- Automated chapter thumbnail generator

---

## Contributing, Credits & License

- **Contributing:** Pull requests, bug reports, and new templates are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
- **Credits:** Built on HyperFrames, Kokoro, Whisper, and Natural Earth — see [NOTICE](NOTICE) for full attributions and workflow credit.
- **License:** [MIT License](LICENSE) — Copyright (c) 2026 `0xbeastano`.
