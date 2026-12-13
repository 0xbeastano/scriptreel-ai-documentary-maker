# Film Kit Prompt

Use this prompt with your coding agent (Antigravity, Claude Code, Gemini CLI, or Codex) inside the `ScriptReel` repository to research any topic (for example: history, science, biography, true crime, or product explainers) and produce `script.md`, `sources.md`, and `shots.json`.

---

```text
Create a new documentary or explainer video in this repository for the topic: "<TOPIC>".
Target length: <TARGET MINUTES, e.g., 10-12 minutes across 6 chapters>.
Film slug: "<slug, e.g. bronze-age-collapse>".

Follow these steps and rules strictly:

1. Scaffold the folder first:
   python engine/run.py init --film <slug>

2. Research and verify facts BEFORE drafting narration:
   - Write every factual claim, name, date, place, and number into `videos/<slug>/sources.md` with primary/secondary citations.
   - Never invent witnesses, dialogue, motives, or dates. If a detail is uncertain, mark it `[CHECK]` in `script.md` and flag it in `sources.md`.

3. Write `videos/<slug>/script.md`:
   - Split into 6-8 chapters using headings `## Chapter N: Title` (~220-450 words per chapter).
   - Write crisp, spoken documentary prose (short sentences, active verbs, natural pauses).
   - Do not include stage directions inside spoken paragraphs.

4. Write `videos/<slug>/shots.json` matching `engine/SCHEMA.md`:
   - One shot every 10-18 seconds of narration.
   - Each shot's `anchor` must copy the exact first 4-6 spoken words of that beat in `script.md`.
   - Use templates from: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `parallax`, `map`, `title_card`, `quote_card`.
   - Insert a `map` or `quote_card` pattern interrupt at least every 60-75 seconds.
   - Every image `prompt` must describe a 16:9 scene with foreground/midground/background depth and ZERO text, letters, numbers, or borders.
   - Default `model` to `"flash"`, reserving `"pro"` for hero establishing shots and `parallax` shots.
   - Add up to 3 `shorts` entries (`start`, `end`, `hook`) if highlights stand out.

5. Check `library/` first and reuse any existing maps, characters, or props where appropriate.

6. When done, run:
   python engine/run.py voice --film <slug>
   python engine/run.py check --film <slug>
   Report any warnings or `[CHECK]` tags to me before generating images.
```
