"""`images` step: generate missing 16:9 text-free images via Gemini API (standard or Batch API)."""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import Any

import requests

from .common import (
    REPO_ROOT,
    extract_style_paragraph,
    film_dir,
    load_dotenv_key,
    load_shots,
    resolve_image_path,
    resolve_style_bible_path,
)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com"


def _build_full_prompt(style_paragraph: str, shot_prompt: str) -> str:
    return (
        f"{style_paragraph}\n\n"
        f"Shot description (16:9, no text): {shot_prompt.strip()} "
        f"16:9, no text. Strictly zero text, zero letters, zero numbers, zero borders, zero watermarks."
    )


def _encode_image_b64(path: Path) -> tuple[str, str]:
    ext = path.suffix.lower()
    mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return mime, data


def _extract_image_bytes(response_json: dict[str, Any]) -> bytes | None:
    candidates = response_json.get("candidates") or []
    for cand in candidates:
        parts = (cand.get("content") or {}).get("parts") or []
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"])
    return None


def _generate_single(
    api_key: str,
    model_id: str,
    prompt_text: str,
    ref_mime: str | None,
    ref_b64: str | None,
    aspect_ratio: str,
    image_size: str,
) -> bytes:
    url = f"{GEMINI_API_BASE}/v1beta/models/{model_id}:generateContent"
    parts: list[dict[str, Any]] = []
    if ref_mime and ref_b64:
        parts.append({"inlineData": {"mimeType": ref_mime, "data": ref_b64}})
    parts.append({"text": prompt_text})
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": parts,
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {
                "aspectRatio": aspect_ratio,
                "imageSize": image_size,
            },
        },
    }
    resp = requests.post(
        url,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=180,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini API HTTP {resp.status_code}: {resp.text[:500]}")
    img_bytes = _extract_image_bytes(resp.json())
    if not img_bytes:
        raise RuntimeError(f"No image returned in response: {json.dumps(resp.json())[:500]}")
    return img_bytes


def _upload_batch_jsonl(api_key: str, jsonl_bytes: bytes, display_name: str) -> str:
    """Upload JSONL to Gemini Files API using resumable upload and return file resource name."""
    start_resp = requests.post(
        f"{GEMINI_API_BASE}/upload/v1beta/files",
        headers={
            "x-goog-api-key": api_key,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(jsonl_bytes)),
            "X-Goog-Upload-Header-Content-Type": "application/jsonl",
            "Content-Type": "application/json",
        },
        json={"file": {"display_name": display_name}},
        timeout=60,
    )
    if start_resp.status_code != 200:
        raise RuntimeError(f"Files API upload start failed ({start_resp.status_code}): {start_resp.text[:400]}")
    upload_url = start_resp.headers["X-Goog-Upload-URL"]
    fin_resp = requests.post(
        upload_url,
        headers={
            "Content-Length": str(len(jsonl_bytes)),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        },
        data=jsonl_bytes,
        timeout=180,
    )
    if fin_resp.status_code != 200:
        raise RuntimeError(f"Files API upload finalize failed ({fin_resp.status_code}): {fin_resp.text[:400]}")
    return fin_resp.json()["file"]["name"]


def _run_batch_for_model(
    api_key: str,
    model_id: str,
    jobs: list[tuple[str, Path, str]],
    ref_mime: str | None,
    ref_b64: str | None,
    aspect_ratio: str,
    image_size: str,
) -> tuple[int, int]:
    """Submit a Gemini Batch API job, poll until done, and write resulting PNGs."""
    lines = []
    out_by_key: dict[str, Path] = {}
    for sid, out_path, prompt_text in jobs:
        out_by_key[sid] = out_path
        parts: list[dict[str, Any]] = []
        if ref_mime and ref_b64:
            parts.append({"inlineData": {"mimeType": ref_mime, "data": ref_b64}})
        parts.append({"text": prompt_text})
        req_obj = {
            "key": sid,
            "request": {
                "contents": [
                    {
                        "role": "user",
                        "parts": parts,
                    }
                ],
                "generationConfig": {
                    "responseModalities": ["IMAGE"],
                    "imageConfig": {
                        "aspectRatio": aspect_ratio,
                        "imageSize": image_size,
                    },
                },
            },
        }
        lines.append(json.dumps(req_obj))
    jsonl_bytes = ("\n".join(lines) + "\n").encode("utf-8")

    print(f"[batch] Uploading {len(jobs)} request(s) for {model_id}...")
    file_name = _upload_batch_jsonl(api_key, jsonl_bytes, f"batch-{model_id}")

    create_resp = requests.post(
        f"{GEMINI_API_BASE}/v1beta/models/{model_id}:batchGenerateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json={
            "batch": {
                "display_name": f"scriptreel-{model_id}",
                "input_config": {"file_name": file_name},
            }
        },
        timeout=60,
    )
    if create_resp.status_code != 200:
        raise RuntimeError(f"Batch create failed ({create_resp.status_code}): {create_resp.text[:500]}")

    batch_name = create_resp.json()["name"]
    print(f"[batch] Submitted {batch_name}. Polling for completion...")

    state = ""
    batch_data: dict[str, Any] = {}
    while True:
        poll = requests.get(
            f"{GEMINI_API_BASE}/v1beta/{batch_name}",
            headers={"x-goog-api-key": api_key},
            timeout=60,
        )
        if poll.status_code != 200:
            raise RuntimeError(f"Batch poll failed ({poll.status_code}): {poll.text[:400]}")
        batch_data = poll.json()
        state = (batch_data.get("metadata") or {}).get("state") or batch_data.get("state", "")
        if state in ("JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"):
            break
        print(f"  status: {state or 'PENDING'}...")
        time.sleep(10)

    if state != "JOB_STATE_SUCCEEDED":
        raise RuntimeError(f"Batch job ended with state {state}: {json.dumps(batch_data)[:500]}")

    # Download output JSONL file
    dest = batch_data.get("dest") or (batch_data.get("response") or {}).get("responsesFile")
    out_file_name = dest.get("fileName") if isinstance(dest, dict) else dest
    if not out_file_name:
        raise RuntimeError(f"Could not find batch output file in: {json.dumps(batch_data)[:500]}")

    dl_resp = requests.get(
        f"{GEMINI_API_BASE}/download/v1beta/{out_file_name}:download?alt=media",
        headers={"x-goog-api-key": api_key},
        timeout=180,
    )
    if dl_resp.status_code != 200:
        raise RuntimeError(f"Batch download failed ({dl_resp.status_code}): {dl_resp.text[:400]}")

    ok, fail = 0, 0
    for line in dl_resp.text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        key = item.get("key")
        resp_obj = item.get("response")
        if key not in out_by_key or not resp_obj:
            print(f"  [FAIL] {key}: {item.get('error', 'missing response')}")
            fail += 1
            continue
        img_bytes = _extract_image_bytes(resp_obj)
        if not img_bytes:
            print(f"  [FAIL] {key}: no inline image in response")
            fail += 1
            continue
        out_path = out_by_key[key]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(img_bytes)
        print(f"  [OK] {key} -> {out_path}")
        ok += 1
    return ok, fail


def run_images(
    slug: str,
    config: dict[str, Any],
    chapter_filter: str | None = None,
    redo_shot_id: str | None = None,
    use_batch: bool = False,
    auto_yes: bool = False,
) -> int:
    data = load_shots(slug, config)
    fdir = film_dir(slug, config)
    style_paragraph = extract_style_paragraph(config)
    style_bible_path = resolve_style_bible_path(config)

    default_model_alias = str(config["images"].get("default_model", "flash"))
    model_map: dict[str, str] = config["images"]["models"]
    pricing: dict[str, dict[str, float]] = config["images"]["pricing_usd"]
    aspect_ratio = str(config["images"].get("aspect_ratio", "16:9"))
    image_size = str(config["images"].get("image_size", "2K"))

    # Collect pending image jobs (deduplicated by target output path)
    jobs: list[tuple[str, str, Path, str]] = []  # (shot_id, model_alias, out_path, full_prompt)
    seen_paths: set[Path] = set()

    for ch in data.get("chapters", []):
        if chapter_filter and not redo_shot_id and ch["id"] != chapter_filter:
            continue
        for shot in ch.get("shots", []):
            sid = shot["id"]
            if redo_shot_id and sid != redo_shot_id:
                continue
            if shot.get("template") == "map":
                continue
            img_ref = shot.get("image")
            if not img_ref:
                continue
            out_path = resolve_image_path(slug, img_ref, config)
            if out_path.exists() and not redo_shot_id:
                continue
            if out_path in seen_paths:
                continue
            shot_prompt = (shot.get("prompt") or "").strip()
            if not shot_prompt:
                print(f"[SKIP] {sid}: missing image '{img_ref}' has no 'prompt' in shots.json")
                continue
            seen_paths.add(out_path)
            alias = str(shot.get("model") or default_model_alias)
            if alias not in model_map:
                raise ValueError(f"{sid}: unknown model alias '{alias}'")
            jobs.append((sid, alias, out_path, _build_full_prompt(style_paragraph, shot_prompt)))

    if redo_shot_id and not jobs:
        print(f"ERROR: Shot '{redo_shot_id}' not found or has no image/prompt.")
        return 1

    if not jobs:
        print(f"All images for '{slug}' already exist. Nothing to generate.")
        return 0

    api_key = load_dotenv_key("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: GEMINI_API_KEY not found in .env (API key is loaded ONLY from .env).")
        return 1

    # Cost estimate
    mode_key = "batch" if use_batch else "standard"
    counts: dict[str, int] = {}
    total_cost = 0.0
    for _, alias, _, _ in jobs:
        counts[alias] = counts.get(alias, 0) + 1
        unit = float(pricing.get(alias, {}).get(mode_key, 0.067))
        total_cost += unit

    print(f"=== IMAGE GENERATION PLAN ({slug}) ===")
    print(f"Mode: {'Gemini Batch API (50% discount)' if use_batch else 'Standard synchronous API'} | Single-pass")
    for alias, cnt in counts.items():
        unit = float(pricing.get(alias, {}).get(mode_key, 0.067))
        print(f"  - {alias} ({model_map[alias]}): {cnt} image(s) x ~${unit:.3f} = ~${cnt * unit:.2f}")
    print(f"Estimated total: ~${total_cost:.2f} USD for {len(jobs)} image(s)")

    if not auto_yes:
        ans = input("Proceed? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            print("Cancelled.")
            return 0

    if style_bible_path is not None:
        ref_mime, ref_b64 = _encode_image_b64(style_bible_path)
    else:
        print("Note: style/style-bible.png not found — generating from style.md text prompt only.")
        ref_mime, ref_b64 = None, None
    ok_total, fail_total = 0, 0

    if use_batch:
        by_model: dict[str, list[tuple[str, Path, str]]] = {}
        for sid, alias, out_path, prompt_text in jobs:
            by_model.setdefault(model_map[alias], []).append((sid, out_path, prompt_text))
        for model_id, m_jobs in by_model.items():
            ok, fail = _run_batch_for_model(
                api_key, model_id, m_jobs, ref_mime, ref_b64, aspect_ratio, image_size
            )
            ok_total += ok
            fail_total += fail
    else:
        for sid, alias, out_path, prompt_text in jobs:
            model_id = model_map[alias]
            print(f"[{sid}] Generating with {model_id} -> {out_path.relative_to(REPO_ROOT)}...")
            try:
                img_bytes = _generate_single(
                    api_key, model_id, prompt_text, ref_mime, ref_b64, aspect_ratio, image_size
                )
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(img_bytes)
                print(f"[{sid}] Saved ({len(img_bytes) // 1024} KB)")
                ok_total += 1
            except Exception as exc:
                # Single pass only — no retries
                print(f"[{sid}] FAILED (single-pass, not retrying): {exc}")
                fail_total += 1

    print(f"\nImage generation complete: {ok_total} succeeded, {fail_total} failed.")
    return 1 if fail_total > 0 else 0
