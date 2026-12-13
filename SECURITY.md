# Security Policy

## Supported Versions

Only the latest release on the `main` branch receives security updates.

## Reporting a Vulnerability

If you discover a security vulnerability in ScriptReel (for example: path traversal, command injection in CLI wrappers, unsafe template rendering, or credential leakage):

1. **Do not** open a public GitHub issue with exploit details.
2. Report it privately using GitHub's **Security Advisories** ("Report a vulnerability" under the repository **Security** tab) or contact `0xbeastano` via GitHub.
3. Include steps to reproduce and the affected file or command.

## API Keys & Local Files

- `GEMINI_API_KEY` is read strictly from `.env` in the repository root and is never logged or transmitted anywhere except the official Google Gemini API (`generativelanguage.googleapis.com`).
- Never commit `.env` or any file containing personal credentials.
