# Studio Rules & Agent Instructions

*(Works with Antigravity, Claude Code, Gemini CLI, and Codex.)*

Follow these standing rules for every documentary, explainer, or short video created with `ScriptReel`:

- **Engine first**: Run `python engine/run.py <step> --film <slug>` (using the project `.venv` Python). Never hand-write chapter HTML unless explicitly asked.
- **Prompts & schema**: Read `engine/SCHEMA.md` and the workflow prompts under `prompts/` (`film-kit.md`, `autopilot.md`, `fix.md`) before writing a new episode.
- **HyperFrames skills**: Follow installed HyperFrames skills under `.agents/skills/` (`hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`) when modifying templates or inspecting compositions.

## Format & Chapter Workflow
- **Format**: `1920x1080`, `30fps`, `MP4` (`720p` fast drafts via `draft`).
- **Per-chapter builds**: Long documentaries (10–20 minutes) are built per chapter (`videos/<slug>/chapters/chNN/` -> `videos/<slug>/renders/chNN.mp4`) and joined by `render` into `videos/<slug>/final.mp4` with `0.5s` crossfades.

## Visuals & Motion
- **Art style**: Follow `style/style.md` and `style/style-bible.png` (or `examples/style-example/style.md` as starter fallback). Pass `style-bible.png` as style reference only.
- **No text in images**: Generated images must contain zero text, letters, numbers, or borders. All titles, dates, badges, quotes, and captions are rendered in HTML.
- **Keep frames alive**: No scene may hold a still image without camera motion for more than `4` seconds (handled automatically by 3–4s pause-aligned beats).

## Asset Reuse & Approval
- **Library first**: Check `library/` (`library/maps`, `library/characters`, `library/props`) and reuse existing assets before generating new ones.
- **Cost & approval gates**: Never call `images` without explicit approval if it will spend Gemini API credits. Render a `720p` draft (`draft`) and wait for approval before running a full `1080p` `render`.

## Script & Source Verification
- **Chapter structure**: Split long-form scripts into `6–8` chapters (`~220–450` words per chapter) using `## Chapter N: Title`.
- **Source verification**: Save narration to `videos/<slug>/script.md` and sources to `videos/<slug>/sources.md`. Every name, date, and number spoken in `script.md` must appear in `sources.md`. Mark anything unverified with `[CHECK]` (stripped automatically from `script-voice.md` during `voice`).
- **No invented claims**: Hooks and teasers must never invent witnesses, dialogue, motives, or dates beyond what `sources.md` supports.

## Cross-Platform Toolchain
- Run Python commands using the project virtual environment:
  - Windows: `.venv\Scripts\python.exe engine/run.py <step> ...`
  - macOS / Linux: `.venv/bin/python engine/run.py <step> ...`
- Invoke HyperFrames directly when needed via `node node_modules/hyperframes/bin/hyperframes.mjs <command>` (or `node .agents/skills/hyperframes/scripts/plugin-cli.mjs <command>`).
