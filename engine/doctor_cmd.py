"""`doctor` step: verify dependencies, models, GEMINI_API_KEY, and run a 2-second test render."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .common import (
    REPO_ROOT,
    hyperframes_cache_dir,
    load_dotenv_key,
    probe_duration,
    resolve_hyperframes_cmd,
    resolve_python_bin,
    resolve_style_bible_path,
    resolve_style_md_path,
    resolve_tool_bin,
    resolve_whisper_bin,
    run_hyperframes,
)


def _print_result(ok: bool, label: str, detail: str, fix: str = "") -> bool:
    tag = "PASS" if ok else "FAIL"
    print(f"  [{tag}] {label:<22} {detail}")
    if not ok and fix:
        print(f"         Fix: {fix}")
    return ok


def _parse_version(text: str) -> tuple[int, ...] | None:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not m:
        return None
    return tuple(int(x) for x in m.groups() if x is not None)


def _run_2s_test_render(config: dict[str, Any]) -> tuple[bool, str]:
    """Render a minimal 2-second HyperFrames composition to verify Chrome + FFmpeg + CLI."""
    with tempfile.TemporaryDirectory(prefix="hf-doctor-", ignore_cleanup_errors=True) as tmp:
        proj = Path(tmp)
        comp_dir = proj / "compositions"
        comp_dir.mkdir(parents=True, exist_ok=True)

        hf_json = {
            "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
            "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
            "media": {"autoProxy": False},
        }
        (proj / "hyperframes.json").write_text(json.dumps(hf_json, indent=2), encoding="utf-8")

        scene_html = """<template>
  <style>
    #root { position: absolute; inset: 0; background: #2e4756; overflow: hidden; }
    #card {
      position: absolute; left: 160px; right: 160px; top: 240px; padding: 48px;
      background: #efe6d3; border-left: 8px solid #9e4a36; color: #3e3228;
      font-family: Georgia, serif; font-size: 48px; font-weight: 700;
    }
  </style>
  <div id="root" data-composition-id="s01" data-width="1280" data-height="720">
    <div id="s01-wrap" class="clip" data-start="0" data-duration="2" data-track-index="0">
      <div id="card">ScriptReel · Doctor Check</div>
    </div>
  </div>
  <script>
    window.__timelines = window.__timelines || {};
    const tl = gsap.timeline({ paused: true });
    tl.fromTo("#card", { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.6, ease: "power2.out" }, 0);
    tl.to("#card", { x: 24, duration: 1.3, ease: "none" }, 0.6);
    window.__timelines["s01"] = tl;
  </script>
</template>
"""
        (comp_dir / "s01.html").write_text(scene_html, encoding="utf-8")

        index_html = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1280, height=720" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>* { margin: 0; padding: 0; } html, body, #root { width: 1280px; height: 720px; overflow: hidden; background: #2e4756; }</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="2" data-width="1280" data-height="720" data-fps="30">
      <div id="s01" data-composition-id="s01" data-composition-src="compositions/s01.html" data-start="0" data-duration="2" data-track-index="0" data-track-kind="graphics" data-width="1280" data-height="720"></div>
    </div>
    <script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""
        (proj / "index.html").write_text(index_html, encoding="utf-8")

        out_mp4 = proj / "doctor-test.mp4"
        res = run_hyperframes(
            ["render", "--quality", "draft", "--fps", "30", "--output", str(out_mp4)],
            config,
            cwd=proj,
            capture=True,
        )
        if res.returncode != 0 or not out_mp4.exists():
            err = (res.stderr or res.stdout or "").strip().splitlines()
            tail = err[-1] if err else f"exit code {res.returncode}"
            return False, f"render failed ({tail})"
        dur = probe_duration(out_mp4, config)
        size_kb = max(1, out_mp4.stat().st_size // 1024)
        return True, f"rendered {dur:.2f}s MP4 ({size_kb} KB)"


def run_doctor(config: dict[str, Any]) -> int:
    print("=== SCRIPTREEL DOCTOR ===\n")
    all_ok = True

    # 1. Python 3.11+ & venv packages
    py_bin = resolve_python_bin(config)
    py_ok = False
    py_detail = "not found"
    if py_bin and py_bin.exists():
        try:
            ver_out = subprocess.check_output(
                [str(py_bin), "--version"], text=True, stderr=subprocess.STDOUT
            ).strip()
            ver = _parse_version(ver_out)
            py_ok = bool(ver and (ver[0], ver[1]) >= (3, 11))
            py_detail = f"{ver_out} ({py_bin})"
        except Exception as exc:
            py_detail = str(exc)
    all_ok &= _print_result(
        py_ok,
        "Python 3.11+",
        py_detail,
        "Install Python 3.11+ from https://www.python.org/downloads/ and re-run setup.",
    )

    req_mods = ["yaml", "jinja2", "requests", "dotenv", "PIL", "kokoro_onnx", "soundfile"]
    missing_mods: list[str] = []
    if py_bin and py_bin.exists():
        check_code = (
            "import importlib.util; "
            f"mods={req_mods!r}; "
            "miss=[m for m in mods if importlib.util.find_spec(m) is None]; "
            "print(','.join(miss))"
        )
        try:
            res = subprocess.run([str(py_bin), "-c", check_code], text=True, capture_output=True, check=True)
            out = res.stdout.strip()
            missing_mods = [m for m in out.split(",") if m]
        except Exception:
            missing_mods = req_mods
    else:
        missing_mods = req_mods
    all_ok &= _print_result(
        not missing_mods,
        "Python packages",
        "all installed" if not missing_mods else f"missing: {', '.join(missing_mods)}",
        "Run: .venv/Scripts/pip install -r requirements.txt (Win) or .venv/bin/pip install -r requirements.txt (Mac/Linux).",
    )

    # 2. Node 22+
    node_bin = resolve_tool_bin("node", config)
    node_ok = False
    node_detail = "not found on PATH"
    if node_bin:
        try:
            ver_out = subprocess.check_output([node_bin, "--version"], text=True).strip()
            ver = _parse_version(ver_out)
            node_ok = bool(ver and ver[0] >= 22)
            node_detail = f"{ver_out} ({node_bin})"
        except Exception as exc:
            node_detail = str(exc)
    all_ok &= _print_result(
        node_ok,
        "Node.js 22+",
        node_detail,
        "Install Node.js 22 LTS+ from https://nodejs.org/en/download",
    )

    # 3. FFmpeg & FFprobe
    ffmpeg_bin = resolve_tool_bin("ffmpeg", config)
    ffprobe_bin = resolve_tool_bin("ffprobe", config)
    ff_ok = bool(ffmpeg_bin and ffprobe_bin)
    ff_detail = f"ffmpeg={ffmpeg_bin or 'missing'}, ffprobe={ffprobe_bin or 'missing'}"
    all_ok &= _print_result(
        ff_ok,
        "FFmpeg & FFprobe",
        ff_detail,
        "Install FFmpeg (e.g. winget install Gyan.FFmpeg | brew install ffmpeg | sudo apt install ffmpeg).",
    )

    # 4. Git LFS
    lfs_bin = shutil.which("git-lfs")
    lfs_detail = "not found on PATH"
    if lfs_bin:
        try:
            lfs_detail = subprocess.check_output([lfs_bin, "--version"], text=True).strip().splitlines()[0]
        except Exception:
            lfs_detail = lfs_bin
    all_ok &= _print_result(
        bool(lfs_bin),
        "Git LFS",
        lfs_detail,
        "Install Git LFS from https://git-lfs.com/ and run `git lfs install`.",
    )

    # 5. HyperFrames CLI & skills
    hf_cmd = resolve_hyperframes_cmd(config)
    hf_ok = False
    hf_detail = f"command: {' '.join(hf_cmd)}"
    try:
        res = run_hyperframes(["--version"], config, capture=True)
        if res.returncode == 0 and res.stdout.strip():
            hf_ok = True
            hf_detail = f"v{res.stdout.strip()} ({' '.join(hf_cmd)})"
        else:
            hf_detail = (res.stderr or res.stdout or "failed").strip()
    except Exception as exc:
        hf_detail = str(exc)
    all_ok &= _print_result(
        hf_ok,
        "HyperFrames CLI",
        hf_detail,
        "Run `npm install` in the repository root.",
    )

    skill_candidates = [
        REPO_ROOT / ".agents" / "skills" / "hyperframes" / "SKILL.md",
        Path.home() / ".agents" / "skills" / "hyperframes" / "SKILL.md",
        Path.home() / ".claude" / "skills" / "hyperframes" / "SKILL.md",
    ]
    found_skill = next((p for p in skill_candidates if p.exists()), None)
    skills_ok = found_skill is not None
    all_ok &= _print_result(
        skills_ok,
        "HyperFrames skills",
        f"installed ({found_skill.parent})" if found_skill else "not found in .agents/skills/ or ~/.agents/skills/",
        "Run `npx hyperframes skills update` (or re-run setup script).",
    )

    # 6. Kokoro & Whisper models
    cache_root = hyperframes_cache_dir()
    kokoro_model = cache_root / "tts" / "models" / "kokoro-v1.0.onnx"
    kokoro_voices = cache_root / "tts" / "voices" / "voices-v1.0.bin"
    kokoro_ok = kokoro_model.exists() and kokoro_voices.exists()
    all_ok &= _print_result(
        kokoro_ok,
        "Kokoro TTS models",
        f"cached in {cache_root / 'tts'}" if kokoro_ok else f"missing in {cache_root / 'tts'}",
        "Run setup script or `python engine/run.py demo` to auto-download Kokoro models.",
    )

    wh_bin = resolve_whisper_bin(config)
    wh_model_name = str((config.get("audio") or {}).get("whisper_model", "small.en"))
    wh_model = cache_root / "whisper" / "models" / f"ggml-{wh_model_name}.bin"
    wh_ok = bool(wh_bin and wh_model.exists())
    all_ok &= _print_result(
        wh_ok,
        "Whisper CLI & model",
        f"bin={wh_bin or 'missing'}, model={'OK' if wh_model.exists() else f'missing ggml-{wh_model_name}.bin'}",
        "Run setup script (Win installs .tools/whisper; Mac: `brew install whisper-cpp`) and download model via `hyperframes transcribe`.",
    )

    # 7. Style & map assets
    style_md = resolve_style_md_path(config)
    style_bible = resolve_style_bible_path(config)
    style_detail = f"style.md={style_md.relative_to(REPO_ROOT)}" + (
        f", style-bible={style_bible.relative_to(REPO_ROOT)}" if style_bible else ", style-bible=none (optional)"
    )
    _print_result(style_md.exists(), "Style guide", style_detail, "Create style/style.md or keep examples/style-example/style.md.")

    # 8. GEMINI_API_KEY
    api_key = load_dotenv_key("GEMINI_API_KEY")
    key_ok = bool(api_key and len(api_key) >= 20 and "your_" not in api_key.lower())
    all_ok &= _print_result(
        key_ok,
        "GEMINI_API_KEY",
        "present in .env" if key_ok else "missing or placeholder in .env",
        "Copy .env.example to .env and paste your Gemini API key from https://aistudio.google.com/apikey",
    )

    # 9. 2-second test render
    if hf_ok and ff_ok:
        r_ok, r_detail = _run_2s_test_render(config)
    else:
        r_ok, r_detail = False, "skipped (HyperFrames CLI or FFmpeg missing)"
    all_ok &= _print_result(
        r_ok,
        "2s test render",
        r_detail,
        "Ensure Chrome headless shell can launch (`npx hyperframes browser`) and FFmpeg is on PATH.",
    )

    print()
    if all_ok:
        print("All checks PASSED.")
        return 0
    print("Some checks FAILED. Review the Fix hints above.")
    return 1
