# `shots.json` Schema

`shots.json` (stored at `videos/<slug>/shots.json`) is the single structured input for a film alongside `script.md`.

Shot start and end timestamps are **never** hardcoded—`engine/run.py` automatically matches each shot's `anchor` phrase against Whisper word timings (`audio/chNN.json`). Each shot runs from its `anchor` to the next shot's `anchor`.

---

## Top-Level Fields

| Field | Type | Required | Description |
| --- | --- | :---: | --- |
| `film` | string | Yes | Film slug matching `videos/<slug>/`. |
| `pronunciations` | object | No | Optional `{ "WrittenWord": "PhoneticRespelling" }` map applied when generating `script-voice.md`. |
| `cold_open` | object \| `"off"` | No | Optional Chapter 1 cold open override: `{ "image": "ch01-s01.png", "duration": 4.0, "text": "Hook line", "shot_id": "ch01-s01" }`, or `"off"` to disable. |
| `music` | string | No | Optional filename inside `audio-library/music/` for the film's music bed (when `audio_mix.enabled: true`). |
| `chapters` | array | Yes | Ordered list of chapter objects (`ch01`, `ch02`, ...). |
| `shorts` | array | No | Up to 3 vertical clip specs: `[{ "start": "mm:ss", "end": "mm:ss", "hook": "text" }]`. |

---

## Chapter Object

| Field | Type | Required | Description |
| --- | --- | :---: | --- |
| `id` | string | Yes | Chapter ID (`ch01`, `ch02`, ...), matching `audio/chNN.wav` and `chapters/chNN/`. |
| `title` | string | Yes | Chapter title shown in HTML title cards and YouTube chapter lists. |
| `music` | string | No | Optional per-chapter music filename inside `audio-library/music/`. |
| `shots` | array | Yes | Ordered list of shot objects for this chapter. |

---

## Shot Object

| Field | Type | Required | Description |
| --- | --- | :---: | --- |
| `id` | string | Yes | Unique shot ID (`ch01-s01`). |
| `anchor` | string | Yes | First 3–6 spoken words of narration where this shot begins. Fuzzy-matched against `audio/chNN.json`. |
| `template` | string | Yes | One of: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `parallax`, `map`, `title_card`, `quote_card`. |
| `image` | string | Conditional | Filename under `videos/<slug>/images/` (e.g. `ch01-s01.png`) or repo library path (`library/props/longship-hero.png`). Required for all templates except `map`, `title_card`, and `quote_card`. |
| `prompt` | string | Conditional | Scene description for Gemini image generation (required only when `image` is new and does not exist yet). |
| `model` | string | No | `"flash"` (Nano Banana 2.1, default) or `"pro"` (Nano Banana Pro). |
| `beats` | array \| `"off"` | No | Override automatic 3–4s beat splitting: `"off"`, or `[{ "move": "wide|push_in|pan_left|pan_right|zoom_out|parallax", "focus": "label from focus.json" }]`. |
| `ambient` | string \| `"off"` | No | Override ambient motion layer (`"mist"`, `"shimmer"`, `"flicker"`, `"dust"`, or `"off"`). |
| `sfx` | string \| object | No | Optional SFX filename under `audio-library/sfx/` (e.g. `"waves.mp3"` or `{ "file": "waves.mp3", "volume": 0.45 }`). |
| `overlay` | object | No | Optional HTML text overlay: `{ "label", "sublabel", "date", "quote", "attribution", "position", "at", "fade_out", "chapter_title", "chapter_number" }`. |
| `map` | object | Conditional | Required when `template == "map"`: `{ "crop", "motion", "pins": [...], "routes": [...] }`. |
| `crop` | object | No | Optional Ken Burns start/end override for beat 0: `{ "from": {"scale": 1.15, "x": 40, "y": -20}, "to": {"scale": 1.32, "x": 10, "y": -60} }`. |

### `map` Object

| Field | Type | Description |
| --- | --- | --- |
| `crop` | string | Region preset (`northern_britain`, `north_sea`, `english_channel`, `norway_dorset`, `southern_england`, `baltic`, `british_isles`, `north_sea_full`) or auto-framed from `pins`. |
| `motion` | string | Optional camera move: `zoom_in` (default), `zoom_out`, or `pan_right`. |
| `pins` | array | `[{ "name": "Jutland", "label": "Jutland", "lat": 56.2, "lon": 8.2, "kind": "pin" | "region" }]`. |
| `routes` | array | `[{ "from": "Baltic Coast", "to": "Jutland", "dashed": false }]`. Set `"dashed": true` for uncertain or reconstructed routes. |

---

## Complete Example

```json
{
  "film": "amber-trade-demo",
  "cold_open": {
    "image": "ch01-s01.png",
    "duration": 4.0,
    "text": "How Baltic Amber Reached the Shores of Britain",
    "shot_id": "ch01-s01"
  },
  "chapters": [
    {
      "id": "ch01",
      "title": "Gold of the Northern Sea",
      "shots": [
        {
          "id": "ch01-s01",
          "anchor": "Along the southern Baltic coast",
          "image": "ch01-s01.png",
          "prompt": "Wooden planked coastal boat resting on damp gravel shore beside pine trees in soft morning mist.",
          "model": "pro",
          "template": "parallax",
          "sfx": { "file": "waves.mp3", "volume": 0.4 },
          "overlay": {
            "chapter_number": "Chapter I",
            "chapter_title": "Gold of the Northern Sea"
          }
        },
        {
          "id": "ch01-s02",
          "anchor": "From those shores fossilized resin",
          "image": "ch01-s02.png",
          "prompt": "Carved translucent golden amber beads on folded linen beside a bronze balance scale.",
          "model": "flash",
          "template": "zoom_in",
          "beats": [
            { "move": "wide" },
            { "move": "push_in", "focus": "amber beads" },
            { "move": "pan_right" }
          ],
          "overlay": {
            "label": "Baltic Coast",
            "sublabel": "Bronze Age Trade Route"
          }
        }
      ]
    }
  ],
  "shorts": [
    {
      "start": "00:00",
      "end": "00:35",
      "hook": "Why ancient traders crossed Europe for golden sea resin"
    }
  ]
}
```
