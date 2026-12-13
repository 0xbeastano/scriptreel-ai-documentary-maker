"""`init` step: scaffold a new film folder under videos/<slug>/."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .common import REPO_ROOT, film_dir


def run_init(slug: str, config: dict[str, Any], force: bool = False) -> int:
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", slug):
        print(f"ERROR: Invalid film slug '{slug}'. Use lowercase letters, numbers, and hyphens only (e.g. 'roman-britain').")
        return 1

    fdir = film_dir(slug, config)
    for sub in ("images", "audio", "renders"):
        (fdir / sub).mkdir(parents=True, exist_ok=True)

    title_guess = slug.replace("-", " ").title()

    script_template = f"""# {title_guess}

## Chapter 1: Opening Scene

Write your narration here. Mark any unverified claim with [CHECK] until confirmed in sources.md.

## Chapter 2: Turning Point

Continue the story in 220-450 word chapters (about 1.5-3 minutes each).
"""

    sources_template = f"""# Sources — {title_guess}

List every primary and secondary source used in `script.md`.
Every name, date, and number spoken in the script must be verified here.

## Primary Sources
- Author, *Work* (date) — [link or edition]

## Secondary Sources
- Author, *Title* (year) — [details]
"""

    shots_template = {
        "film": slug,
        "pronunciations": {},
        "cold_open": {
            "image": "ch01-s01.png",
            "duration": 4.0,
            "text": f"{title_guess} — Opening Hook",
            "shot_id": "ch01-s01",
        },
        "chapters": [
            {
                "id": "ch01",
                "title": "Opening Scene",
                "shots": [
                    {
                        "id": "ch01-s01",
                        "anchor": "Write your narration here",
                        "image": "ch01-s01.png",
                        "prompt": "Describe the 16:9 text-free opening scene with clear foreground, midground, and background depth.",
                        "model": "flash",
                        "template": "zoom_in",
                        "overlay": {
                            "chapter_number": "Chapter I",
                            "chapter_title": "Opening Scene",
                        },
                    }
                ],
            }
        ],
        "shorts": [],
    }

    files: list[tuple[Path, str]] = [
        (fdir / "script.md", script_template),
        (fdir / "sources.md", sources_template),
        (fdir / "shots.json", json.dumps(shots_template, indent=2) + "\n"),
    ]

    for path, content in files:
        if path.exists() and not force:
            print(f"  [SKIP] Already exists: {path.relative_to(REPO_ROOT)}")
        else:
            path.write_text(content, encoding="utf-8")
            print(f"  [CREATED] {path.relative_to(REPO_ROOT)}")

    print(f"\nInitialized film '{slug}' at {fdir.relative_to(REPO_ROOT)}")
    print("Next steps:")
    print(f"  1. Edit {fdir.relative_to(REPO_ROOT) / 'script.md'}, sources.md, and shots.json")
    print(f"  2. python engine/run.py voice --film {slug}")
    print(f"  3. python engine/run.py check --film {slug}")
    return 0
