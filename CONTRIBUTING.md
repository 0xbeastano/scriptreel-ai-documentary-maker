# Contributing to ScriptReel

Thank you for helping improve **ScriptReel**! Every pull request, bug report, template improvement, or showcase video makes the project better for everyone.

## Local Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/<your-username>/scriptreel-ai-documentary-maker.git
   cd scriptreel-ai-documentary-maker
   ```
2. Run the setup script for your platform:
   - Windows: `.\setup.ps1`
   - macOS / Linux: `chmod +x setup.sh && ./setup.sh`
3. Verify your local environment passes all toolchain checks:
   ```bash
   python engine/run.py doctor
   python engine/run.py demo
   ```

## Guidelines

- **Keep it cross-platform:** Use `pathlib.Path` and `resolve_tool_bin` / `resolve_python_bin` in `engine/common.py` so features work on Windows, macOS, and Linux.
- **No secrets or personal assets:** Never commit `.env`, API keys, `videos/`, `style/`, model binaries, or large rendered MP4s.
- **Keep HTML templates valid:** Whenever modifying files under `engine/templates/`, run `build` on `demo-film` (both landscape and `--format vertical`) so `hyperframes check --json` passes with 0 errors.
- **Honest docs:** Update `README.md` and `engine/SCHEMA.md` when adding CLI flags or `config.yaml` options.

## Submitting a Pull Request

1. Create a focused branch (`feat/my-feature` or `fix/my-fix`).
2. Test with `doctor` and `demo` (and `storyboard` / `--format vertical` if touching templates or rendering).
3. Open a pull request using the PR template and describe what you tested.
