# Autopilot Production Prompt

Use this prompt when you already have `script.md`, `sources.md`, and `shots.json` (or want the agent to build and verify a film chapter-by-chapter up to the draft review gate).

---

```text
Run the documentary production pipeline for film `<slug>` using `engine/run.py`.

1. Verify environment health first:
   python engine/run.py doctor

2. Generate narration audio (Kokoro TTS) and word timings (Whisper):
   python engine/run.py voice --film <slug>

3. Validate schema, anchor matches, shot durations (5s-18s), and pattern interrupts (>75s):
   python engine/run.py check --film <slug>
   If `check` reports unmatched anchors, out-of-range durations, or map errors, fix `shots.json` first and re-run `check` until it passes.

4. Before calling `images`, confirm whether I want to spend Gemini API credits (show the dry-run plan or ask first). Once approved:
   python engine/run.py images --film <slug> --batch --yes
   python engine/run.py focus --film <slug>
   python engine/run.py cutout --film <slug>

5. Build HyperFrames compositions and render a 720p draft of Chapter 1 for review:
   python engine/run.py build --film <slug>
   python engine/run.py draft --film <slug> --chapter ch01

6. STOP after the Chapter 1 draft is ready and present:
   - Exact chapter audio durations
   - Any missing assets or warnings
   - Path to `videos/<slug>/renders/ch01-engine-draft.mp4`
   Wait for my approval before running the final 1080p render (`python engine/run.py render --film <slug>`) and shorts (`python engine/run.py shorts --film <slug>`).
```
