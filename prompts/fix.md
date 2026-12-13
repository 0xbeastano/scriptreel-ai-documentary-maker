# Fix & Troubleshoot Prompt

Use this prompt when `check`, `voice`, `build`, or `render` fails or produces timing/layout issues.

---

```text
Diagnose and fix errors in film `<slug>` (`videos/<slug>/`).

1. Run diagnostics:
   python engine/run.py check --film <slug>

2. Fix common issues directly without breaking `script.md` facts:
   - Unmatched Whisper anchor: inspect `videos/<slug>/audio/chNN.json` to see how Whisper spelled proper nouns or numbers. Either adjust `anchor` in `shots.json` to match 3-6 words near that timestamp, OR add a phonetic entry in `shots.json` -> `pronunciations` and re-run `python engine/run.py voice --film <slug> --chapter chNN --redo 1`.
   - Shot duration <5s or >18s: shift the following shot's `anchor` earlier/later in `shots.json`, or split a long shot into two shots.
   - Pattern interrupt warning (>75s without map/quote_card/title_card): convert a mid-chapter shot to `map` or `quote_card`.
   - Map pin/route errors: ensure every `routes[].from` and `routes[].to` matches a `name` in that shot's `map.pins` (or provides `from_lat`/`from_lon`/`to_lat`/`to_lon`).
   - HyperFrames build/check failure: inspect the failing `videos/<slug>/chapters/chNN/` output and run `python engine/run.py build --film <slug> --chapter chNN` after fixing templates or inputs.

3. Re-run `check` and `build` for the affected chapter, then render a 720p draft (`python engine/run.py draft --film <slug> --chapter chNN`) to confirm the fix cleanly.
```
