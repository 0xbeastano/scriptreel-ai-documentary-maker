const STEPS = [
  {
    title: "1. Topic & Verified Script (script.md + sources.md)",
    body: "Start with a topic or research prompt. Split your narration into chapters in script.md and record every date, name, and figure in sources.md. Uncertain facts are tagged [CHECK] so they are never spoken until verified.",
    cmd: "python engine/run.py init --film my-topic"
  },
  {
    title: "2. Shot List & Visual Prompts (shots.json)",
    body: "List one shot every 10-18 seconds using a short spoken anchor phrase (first 3-6 words of the beat). Choose templates like zoom_in, parallax, map, title_card, or quote_card.",
    cmd: "See engine/SCHEMA.md and prompts/film-kit.md"
  },
  {
    title: "3. Local Voice & Word Timings (Kokoro + Whisper)",
    body: "ScriptReel strips [CHECK] tags into script-voice.md, synthesizes free local narration with Kokoro-82M, and transcribes word-level timestamps with Whisper small.en.",
    cmd: "python engine/run.py voice --film my-topic"
  },
  {
    title: "4. Anchor Validation & Pattern Interrupts (check)",
    body: "Matches every shot anchor automatically against Whisper timestamps, flags missing assets, checks 5-18s shot pacing, and alerts on 75s+ stretches without a map or quote card.",
    cmd: "python engine/run.py check --film my-topic"
  },
  {
    title: "5. Style-Locked Artwork, Focus & Parallax Cutouts (Gemini)",
    body: "Generates 16:9 text-free illustrations via Gemini (50% cheaper with --batch), caches 3-5 focal points per image with gemini-2.5-flash, and separates foreground layers for parallax shots.",
    cmd: "python engine/run.py images --film my-topic --batch && python engine/run.py focus --film my-topic && python engine/run.py cutout --film my-topic"
  },
  {
    title: "6. Build HTML Timeline & Storyboard (HyperFrames)",
    body: "Compiles 3-4s pause-aligned camera beats, paper transitions, Natural Earth map routes, and script-aligned captions. Export a printable PNG + PDF storyboard before rendering.",
    cmd: "python engine/run.py build --film my-topic && python engine/run.py storyboard --film my-topic"
  },
  {
    title: "7. Render 1080p, Vertical Reels, SRT & Trailer",
    body: "Review a fast 720p draft, render final 1080p chapters with 0.5s crossfades and YouTube chapter timestamps, or pass --format vertical for native 1080x1920 Shorts and Reels.",
    cmd: "python engine/run.py render --film my-topic && python engine/run.py shorts --film my-topic"
  }
];

document.addEventListener("DOMContentLoaded", () => {
  const buttons = document.querySelectorAll(".step-btn");
  const titleEl = document.getElementById("step-title");
  const bodyEl = document.getElementById("step-body");
  const cmdEl = document.getElementById("step-cmd");

  if (buttons.length && titleEl && bodyEl && cmdEl) {
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.step || 0);
        const step = STEPS[idx];
        if (!step) return;
        buttons.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        titleEl.textContent = step.title;
        bodyEl.textContent = step.body;
        cmdEl.textContent = step.cmd;
      });
    });
  }

  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const targetId = btn.getAttribute("data-copy");
      const target = targetId ? document.getElementById(targetId) : null;
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.textContent.trim());
        const prev = btn.textContent;
        btn.textContent = "Copied!";
        setTimeout(() => {
          btn.textContent = prev;
        }, 1400);
      } catch {
        btn.textContent = "Select text";
      }
    });
  });
});
