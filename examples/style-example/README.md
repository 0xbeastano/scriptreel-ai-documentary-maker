# Creating Your Channel's Style Bible

Every video generated with `ScriptReel` looks cohesive when every AI image shares the same **style guide (`style/style.md`)** and **reference image (`style/style-bible.png`)**.

## 1. Copy This Example Into `style/`

From the repository root:

```bash
mkdir -p style
cp examples/style-example/style.md style/style.md
```

On Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force style | Out-Null
Copy-Item examples\style-example\style.md style\style.md
```

## 2. Customize `style/style.md` (Optional)

Edit the **Reusable Style Paragraph** inside `style/style.md` to match the aesthetic you want for your channel (for example: woodcut engraving, gouache storybook, charcoal & sepia archival illustration, or cut-paper diorama).

Keep the last two rules in your paragraph:
- Clear **foreground / midground / background** separation for camera motion and parallax cutouts.
- **Strictly zero text, letters, numbers, borders, or watermarks** in generated images.

## 3. Generate Your Own `style/style-bible.png`

Create one signature `16:9` landscape reference image that demonstrates your palette, lighting, and material texture without text:

1. Open [Google AI Studio](https://aistudio.google.com/) or the Gemini app (or your preferred image generator).
2. Paste your **Reusable Style Paragraph** from `style/style.md` followed by a neutral landscape subject (for example: *"A quiet coastal harbor at dawn with stone pier, small wooden boat, and distant hills"*).
3. Verify the generated image has **zero text or watermarks** and matches the mood you want for your whole channel.
4. Save it as `style/style-bible.png`.

> **Tip:** `engine/run.py images` automatically passes `style/style-bible.png` as a style-only reference alongside every prompt in `shots.json`. If `style/style-bible.png` does not exist yet, the engine falls back to text-only style prompting from `style.md`.
