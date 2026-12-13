"""Shared configuration, cross-platform path resolution, .env loading, and CLI helpers."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = ENGINE_DIR / "config.yaml"

VALID_TEMPLATES = (
    "zoom_in",
    "zoom_out",
    "pan_left",
    "pan_right",
    "parallax",
    "map",
    "title_card",
    "quote_card",
)

VALID_MODELS = ("flash", "pro")


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load engine/config.yaml."""
    cfg_path = path or CONFIG_PATH
    with cfg_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_dotenv_key(key_name: str = "GEMINI_API_KEY") -> str | None:
    """Load API key ONLY from the repository .env file."""
    env_path = REPO_ROOT / ".env"
    if not env_path.exists():
        return None
    try:
        from dotenv import dotenv_values  # type: ignore

        values = dotenv_values(env_path)
        val = values.get(key_name)
        if val:
            return str(val).strip()
    except ImportError:
        pass
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key_name:
            return v.strip().strip('"').strip("'")
    return None


def film_dir(slug: str, config: dict[str, Any]) -> Path:
    videos_rel = config["paths"].get("videos_dir", "videos")
    return REPO_ROOT / videos_rel / slug


def load_shots(slug: str, config: dict[str, Any]) -> dict[str, Any]:
    path = film_dir(slug, config) / "shots.json"
    if not path.exists():
        raise FileNotFoundError(f"shots.json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_image_path(slug: str, image_ref: str, config: dict[str, Any]) -> Path:
    """Resolve an image reference (relative to film images/ or repo library/)."""
    norm = image_ref.replace("\\", "/").lstrip("/")
    if norm.startswith("library/"):
        return REPO_ROOT / norm
    if norm.startswith("images/"):
        return film_dir(slug, config) / norm
    return film_dir(slug, config) / "images" / norm


def resolve_cutout_path(slug: str, shot_id: str, config: dict[str, Any]) -> Path:
    return film_dir(slug, config) / "images" / "cutouts" / f"{shot_id}-fg.png"


def resolve_style_md_path(config: dict[str, Any]) -> Path:
    """Return configured style.md if present, falling back to examples/style-example/style.md."""
    configured = REPO_ROOT / config["paths"].get("style_md", "style/style.md")
    if configured.exists():
        return configured
    example = REPO_ROOT / "examples" / "style-example" / "style.md"
    if example.exists():
        return example
    return configured


def resolve_style_bible_path(config: dict[str, Any]) -> Path | None:
    """Return style-bible.png path if it exists, otherwise None."""
    p = REPO_ROOT / config["paths"].get("style_bible", "style/style-bible.png")
    return p if p.exists() else None


def extract_style_paragraph(config: dict[str, Any]) -> str:
    """Read the reusable style paragraph from style.md (or example style.md)."""
    style_path = resolve_style_md_path(config)
    text = style_path.read_text(encoding="utf-8")
    m = re.search(
        r"##\s+Reusable Style Paragraph.*?\n+((?:>.*\n?)+)",
        text,
        flags=re.IGNORECASE,
    )
    if m:
        lines = [ln.lstrip("> ").rstrip() for ln in m.group(1).splitlines()]
        joined = " ".join(ln for ln in lines if ln).strip()
        if joined:
            return joined
    m2 = re.search(r"^>\s*(.+)$", text, flags=re.MULTILINE)
    if m2:
        return m2.group(1).strip()
    raise ValueError(f"Could not extract style paragraph from {style_path}")


def resolve_python_bin(config: dict[str, Any]) -> Path | None:
    """Locate the project venv Python across Windows, macOS, and Linux."""
    tc = config.get("toolchain") or {}
    cfg_py = str(tc.get("python", "") or "").strip()
    candidates: list[Path] = []
    if cfg_py and cfg_py.lower() != "auto":
        candidates.append(REPO_ROOT / cfg_py)
    if sys.platform == "win32":
        candidates.append(REPO_ROOT / ".venv" / "Scripts" / "python.exe")
    else:
        candidates.append(REPO_ROOT / ".venv" / "bin" / "python")
    for p in candidates:
        if p.exists():
            return p
    return Path(sys.executable) if sys.executable else None


def resolve_whisper_bin(config: dict[str, Any]) -> Path | None:
    """Locate whisper-cli binary across Windows, macOS, and Linux if present."""
    tc = config.get("toolchain") or {}
    cfg_wh = str(tc.get("whisper", "") or "").strip()
    candidates: list[Path] = []
    if cfg_wh and cfg_wh.lower() != "auto":
        candidates.append(REPO_ROOT / cfg_wh)
    if sys.platform == "win32":
        candidates.extend([
            REPO_ROOT / ".tools" / "whisper" / "Release" / "whisper-cli.exe",
            REPO_ROOT / ".tools" / "whisper" / "whisper-cli.exe",
        ])
    else:
        candidates.extend([
            REPO_ROOT / ".tools" / "whisper" / "whisper-cli",
            REPO_ROOT / ".tools" / "whisper" / "build" / "bin" / "whisper-cli",
            Path("/opt/homebrew/bin/whisper-cli"),
            Path("/usr/local/bin/whisper-cli"),
        ])
    for p in candidates:
        if p.exists():
            return p
    on_path = shutil.which("whisper-cli")
    return Path(on_path) if on_path else None


def resolve_tool_bin(name: str, config: dict[str, Any]) -> str | None:
    """Resolve a system binary name or configured path (ffmpeg, ffprobe, node, git-lfs)."""
    tc = config.get("toolchain") or {}
    configured = str(tc.get(name, "") or "").strip()
    if configured and configured.lower() != "auto":
        p = Path(configured)
        if p.exists():
            return str(p)
        found = shutil.which(configured)
        if found:
            return found
    return shutil.which(name)


def resolve_hyperframes_cmd(config: dict[str, Any]) -> list[str]:
    """Build cross-platform command prefix to invoke HyperFrames CLI."""
    node_bin = resolve_tool_bin("node", config) or "node"
    tc = config.get("toolchain") or {}
    cfg_cli = str(tc.get("hyperframes_cli", "") or "").strip()

    mjs_candidates = [
        REPO_ROOT / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs",
        REPO_ROOT / ".agents" / "skills" / "hyperframes" / "scripts" / "plugin-cli.mjs",
    ]
    if cfg_cli and cfg_cli.lower() != "auto":
        mjs_candidates.insert(0, REPO_ROOT / cfg_cli)

    for cand in mjs_candidates:
        if cand.exists():
            return [node_bin, str(cand)]

    hf_bin = shutil.which("hyperframes")
    if hf_bin:
        return [hf_bin]

    npx_name = "npx.cmd" if sys.platform == "win32" else "npx"
    npx_bin = shutil.which(npx_name) or npx_name
    return [npx_bin, "--yes", "hyperframes"]


def hyperframes_cache_dir() -> Path:
    """Return HyperFrames cache root across Windows, macOS, and Linux."""
    env_cache = os.environ.get("HYPERFRAMES_CACHE_DIR")
    if env_cache:
        return Path(env_cache)
    return Path.home() / ".cache" / "hyperframes"


def hyperframes_env(config: dict[str, Any]) -> dict[str, str]:
    """Return environment dict configured with local Kokoro venv and whisper-cli."""
    env = os.environ.copy()
    py = resolve_python_bin(config)
    wh = resolve_whisper_bin(config)
    if py and py.exists():
        env["HYPERFRAMES_PYTHON"] = str(py)
    if wh and wh.exists():
        env["HYPERFRAMES_WHISPER_PATH"] = str(wh)
    return env


def run_hyperframes(
    args: list[str],
    config: dict[str, Any],
    cwd: Path | None = None,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Invoke the local HyperFrames CLI cross-platform."""
    cmd = [*resolve_hyperframes_cmd(config), *args]
    return subprocess.run(
        cmd,
        cwd=str(cwd or REPO_ROOT),
        env=hyperframes_env(config),
        text=True,
        capture_output=capture,
        encoding="utf-8",
        errors="replace",
    )


def probe_duration(media_path: Path, config: dict[str, Any]) -> float:
    """Get exact media duration in seconds via ffprobe."""
    ffprobe_bin = resolve_tool_bin("ffprobe", config) or "ffprobe"
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    res = subprocess.run(cmd, text=True, capture_output=True, check=True)
    return float(res.stdout.strip())


def parse_mm_ss(ts: str) -> float:
    """Parse 'mm:ss' or 'hh:mm:ss' or raw seconds into float seconds."""
    ts = str(ts).strip()
    if ":" not in ts:
        return float(ts)
    parts = [float(p) for p in ts.split(":")]
    if len(parts) == 2:
        return parts[0] * 60.0 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600.0 + parts[1] * 60.0 + parts[2]
    raise ValueError(f"Invalid timestamp format: {ts}")


def format_yt_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS (or H:MM:SS if >= 1 hour) for YouTube chapters."""
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def roman_numeral(n: int) -> str:
    """Convert small integer (1..39) to Roman numeral."""
    pairs = [
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ]
    out = []
    val = n
    for k, sym in pairs:
        while val >= k:
            out.append(sym)
            val -= k
    return "".join(out) or str(n)
