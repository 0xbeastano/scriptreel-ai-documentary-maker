#!/usr/bin/env bash
# ScriptReel Setup Script (macOS & Linux)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

echo "=== ScriptReel Setup (macOS / Linux) ==="

MISSING=()

# 1. Check required system tools (Node 22+, Python 3.11+, ffmpeg, git-lfs)
if ! command -v node >/dev/null 2>&1; then
  MISSING+=("Node.js 22+ -> https://nodejs.org/en/download (or: brew install node@22)")
else
  NODE_VER="$(node -v | sed 's/^v//')"
  NODE_MAJOR="${NODE_VER%%.*}"
  if [ "$NODE_MAJOR" -lt 22 ]; then
    MISSING+=("Node.js 22+ (found v$NODE_VER) -> https://nodejs.org/en/download")
  else
    echo "  [OK] Node.js v$NODE_VER"
  fi
fi

PYTHON_BIN=""
for cand in python3 python3.12 python3.11 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
      PYTHON_BIN="$cand"
      echo "  [OK] $("$cand" --version)"
      break
    fi
  fi
done
if [ -z "$PYTHON_BIN" ]; then
  MISSING+=("Python 3.11+ -> https://www.python.org/downloads/ (or: brew install python@3.12 / sudo apt install python3)")
fi

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  MISSING+=("FFmpeg & FFprobe -> https://ffmpeg.org/download.html (or: brew install ffmpeg / sudo apt install ffmpeg)")
else
  echo "  [OK] FFmpeg & FFprobe"
fi

if ! command -v git-lfs >/dev/null 2>&1; then
  MISSING+=("Git LFS -> https://git-lfs.com/ (or: brew install git-lfs / sudo apt install git-lfs)")
else
  echo "  [OK] Git LFS"
fi

if [ "${#MISSING[@]}" -gt 0 ]; then
  echo ""
  echo "Missing required dependencies:"
  for item in "${MISSING[@]}"; do
    echo "  - $item"
  done
  echo ""
  echo "Install the missing tools above, open a new terminal, and re-run ./setup.sh"
  exit 1
fi

# 2. Create Python venv and install requirements
VENV_PY="$REPO_ROOT/.venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo ""
  echo "[1/5] Creating Python virtual environment (.venv)..."
  "$PYTHON_BIN" -m venv .venv
else
  echo ""
  echo "[1/5] Using existing .venv"
fi

echo "Installing Python dependencies from requirements.txt..."
"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install -r requirements.txt

# 3. Install HyperFrames and its skills
echo ""
echo "[2/5] Installing HyperFrames CLI (node_modules) and skills..."
npm install

HF_BIN="$REPO_ROOT/node_modules/hyperframes/bin/hyperframes.mjs"
node "$HF_BIN" skills update

# 4. Warm up Kokoro + Whisper models
echo ""
echo "[3/5] Downloading Kokoro TTS and Whisper small.en models..."
export HYPERFRAMES_PYTHON="$VENV_PY"

TMP_WAV="$(mktemp /tmp/hf-setup-warmup.XXXXXX.wav)"
TMP_JSON="${TMP_WAV%.wav}.json"
trap 'rm -f "$TMP_WAV" "$TMP_JSON"' EXIT

echo "Downloading / verifying Kokoro TTS model and voices..."
node "$HF_BIN" tts "Setup check." --voice bm_george --output "$TMP_WAV"

echo "Downloading / verifying Whisper small.en model..."
if ! node "$HF_BIN" transcribe "$TMP_WAV" --engine whisper --model small.en --json >/dev/null; then
  echo "Note: Whisper auto-build/download needed a native compiler or Homebrew package."
  echo "  macOS: brew install whisper-cpp"
  echo "  Linux: sudo apt install build-essential cmake (then re-run ./setup.sh)"
fi

# 5. Copy .env.example to .env if missing
echo ""
echo "[4/5] Checking .env configuration..."
if [ ! -f "$REPO_ROOT/.env" ]; then
  cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
  echo "Created .env from .env.example."
  echo "To enable AI image generation and focal-point detection:"
  echo "  1. Get a key at https://aistudio.google.com/apikey"
  echo "  2. Open .env and set GEMINI_API_KEY=your_key_here"
else
  echo ".env already exists."
fi

# 6. Run engine doctor
echo ""
echo "[5/5] Running engine doctor..."
set +e
"$VENV_PY" engine/run.py doctor
DOC_EXIT=$?
set -e

echo ""
echo "=== Setup Complete ==="
if [ "$DOC_EXIT" -ne 0 ]; then
  echo "Review any [FAIL] lines above (for example, adding GEMINI_API_KEY to .env), then try:"
else
  echo "Everything passed! Try the demo film:"
fi
echo "  .venv/bin/python engine/run.py demo"
exit 0
