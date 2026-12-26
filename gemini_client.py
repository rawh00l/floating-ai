"""Lightweight zero-dependency Gemini API client with auto model discovery and SSE streaming."""

from __future__ import annotations

import base64
import json
import re
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

# Excluded specialized non-chat model keywords
_EXCLUDED_MODEL_KEYWORDS = (
    "embedding",
    "imagen",
    "veo",
    "lyria",
    "tts",
    "native-audio",
    "audio",
    "robotics",
    "computer-use",
    "deep-research",
    "aqa",
    "bisect",
    "image",
)

# Simple in-memory cache per API key suffix so every prompt doesn't hit /models
_model_cache_lock = threading.Lock()
_cached_models_by_key: dict[str, list[str]] = {}
_working_model_by_key: dict[str, str] = {}


class GeminiError(Exception):
    """Raised when the Gemini API returns an error or cannot be reached."""


def build_user_parts(prompt: str, png_bytes: bytes | None = None) -> list[dict]:
    """Build Gemini content parts with optional inline PNG screenshot."""
    parts: list[dict] = [{"text": prompt}]
    if png_bytes:
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/png",
                    "data": base64.b64encode(png_bytes).decode("ascii"),
                }
            }
        )
    return parts
def _extract_error_message(raw_body: str, status_code: int) -> str:
    try:
        data = json.loads(raw_body)
        err = data.get("error", {})
        msg = err.get("message")
        if msg:
            return f"API Error ({status_code}): {msg}"
    except json.JSONDecodeError:
        pass
    return f"HTTP Error {status_code}: {raw_body[:300] or 'Unknown error'}"


def _is_model_unavailable_error(status_code: int, message: str) -> bool:
    if status_code in (404, 500, 502, 503, 504):
        return True
    lower = message.lower()
    if status_code == 429:
        # Free-tier limit: 0 or per-model quota exhaustion -> try next compatible model
        return "limit: 0" in lower or "free_tier" in lower or "quota" in lower
    return status_code == 400 and any(
        hint in lower
        for hint in (
            "not found",
            "deprecated",
            "no longer available",
            "not supported for generatecontent",
            "shut down",
            "unsupported model",
        )
    )


def _model_rank(name: str) -> tuple[int, int, tuple[int, int], int, int, str]:
    """Rank Gemini chat models: Flash tiers first (newest version first), then Flash-Lite, Pro, others."""
    lower = name.lower()
    is_gemini = 1 if lower.startswith("gemini-") else 0

    # Extract major.minor version (e.g., gemini-3.5-flash -> (3, 5), gemini-3-flash -> (3, 0))
    match = re.search(r"gemini-(\d+)(?:\.(\d+))?", lower)
    if match:
        version = (int(match.group(1)), int(match.group(2) or 0))
    else:
        version = (0, 0)

    # Prefer standard flash > flash-lite > pro > specialized/other (e.g. neon)
    if "flash" in lower and "lite" not in lower:
        tier = 3
    elif "flash-lite" in lower or "lite" in lower:
        tier = 2
    elif "pro" in lower:
        tier = 1
    else:
        tier = 0

    # Prefer general / stable over experimental, preview, or dated snapshots
    is_latest_alias = 1 if "latest" in lower else 0
    is_prerelease = (
        "exp" in lower
        or "preview" in lower
        or "neon" in lower
        or bool(re.search(r"-\d{2}-\d{2}|-\d{4}", lower))
    )
    not_experimental = 0 if is_prerelease else 1
    return (is_gemini, tier, version, not_experimental, is_latest_alias, lower)


def list_compatible_models(
    api_key: str,
    force_refresh: bool = False,
    timeout: int = 15,
) -> list[str]:
    """Query Google Gemini API for models supporting generateContent, ranked newest-first."""
    clean_key = api_key.strip()
    if not clean_key:
        raise GeminiError("API key missing hai. Top bar me ⚙ icon par click karke key save karein.")

    cache_key = clean_key[-12:]
    if not force_refresh:
        with _model_cache_lock:
            cached = _cached_models_by_key.get(cache_key)
            if cached:
                return list(cached)

    discovered: list[str] = []
    page_token: str | None = None

    for _ in range(5):  # Safety bound on pagination
        params = {"pageSize": "100"}
        if page_token:
            params["pageToken"] = page_token
        url = f"{API_BASE}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            method="GET",
            headers={"x-goog-api-key": clean_key},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise GeminiError(_extract_error_message(body, exc.code)) from exc
        except urllib.error.URLError as exc:
            raise GeminiError(f"Network error: {exc.reason}") from exc

        for item in data.get("models") or []:
            methods = item.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            raw_name = str(item.get("name", ""))
            short_name = raw_name.removeprefix("models/").strip()
            if not short_name:
                continue
            lower = short_name.lower()
            if any(bad in lower for bad in _EXCLUDED_MODEL_KEYWORDS):
                continue
            discovered.append(short_name)

        page_token = data.get("nextPageToken")
        if not page_token:
            break

    # Deduplicate and sort newest/best first
    unique_sorted = sorted(set(discovered), key=_model_rank, reverse=True)
    if not unique_sorted:
        raise GeminiError("Is API key ke liye koi compatible text model available nahi mila.")

    with _model_cache_lock:
        _cached_models_by_key[cache_key] = list(unique_sorted)
    return unique_sorted


def resolve_model(
    api_key: str,
    requested_model: str,
    preferred_model: str = "",
    force_refresh: bool = False,
) -> str:
    """Resolve 'auto' or blank model to the best known working/compatible model."""
    req = (requested_model or "").strip()
    if not req or req.lower() in ("auto", "latest"):
        cache_key = api_key.strip()[-12:]
        if not force_refresh:
            with _model_cache_lock:
                known = _working_model_by_key.get(cache_key)
                if known:
                    return known
            if preferred_model.strip():
                return preferred_model.strip()
        models = list_compatible_models(api_key, force_refresh=force_refresh)
        return models[0]
    return req


def _stream_once(
    api_key: str,
    model_name: str,
    history: list[dict],
    on_chunk: Callable[[str], None],
    timeout: int,
) -> str:
    clean_model = urllib.parse.quote(model_name, safe="")
    url = f"{API_BASE}/{clean_model}:streamGenerateContent?alt=sse"
    payload = json.dumps({"contents": history}).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )

    chunks: list[str] = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if not data_str or data_str == "[DONE]":
                continue
            try:
                event = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            candidates = event.get("candidates") or []
            if not candidates:
                feedback = event.get("promptFeedback")
                if feedback and feedback.get("blockReason"):
                    raise GeminiError(f"Blocked by safety filter: {feedback['blockReason']}")
                continue

            parts = (candidates[0].get("content") or {}).get("parts") or []
            for part in parts:
                text = part.get("text")
                if text:
                    chunks.append(text)
                    on_chunk(text)

    full_text = "".join(chunks).strip()
    if not full_text:
        raise GeminiError("Empty response mila. Dobara try karein.")
    return full_text


def stream_gemini_reply(
    api_key: str,
    model: str,
    history: list[dict],
    on_chunk: Callable[[str], None],
    preferred_model: str = "",
    timeout: int = 60,
) -> tuple[str, str]:
    """Stream a reply from Gemini and auto-fallback to the latest compatible model if needed.

    Returns (full_reply_text, used_model_name).
    """
    clean_key = api_key.strip()
    if not clean_key:
        raise GeminiError("API key missing hai. Top bar me ⚙ icon par click karke key save karein.")

    is_auto = not (model or "").strip() or model.strip().lower() in ("auto", "latest")
    target_model = resolve_model(clean_key, model, preferred_model=preferred_model)
    cache_key = clean_key[-12:]
    tried: list[str] = []
    last_err_msg = ""

    for attempt in range(8):
        tried.append(target_model)
        got_chunks = False

        def tracked_chunk(text: str) -> None:
            nonlocal got_chunks
            got_chunks = True
            on_chunk(text)

        # Use snappy 6s probe timeout when testing unverified 'auto' candidates
        with _model_cache_lock:
            is_verified = _working_model_by_key.get(cache_key) == target_model
        attempt_timeout = timeout if (not is_auto or is_verified) else min(timeout, 6)

        try:
            reply = _stream_once(clean_key, target_model, history, tracked_chunk, attempt_timeout)
            with _model_cache_lock:
                _working_model_by_key[cache_key] = target_model
            return reply, target_model
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            last_err_msg = _extract_error_message(body, exc.code)
            if not got_chunks and attempt < 7 and _is_model_unavailable_error(exc.code, last_err_msg):
                with _model_cache_lock:
                    if _working_model_by_key.get(cache_key) == target_model:
                        _working_model_by_key.pop(cache_key, None)
                candidates = list_compatible_models(clean_key, force_refresh=(attempt == 0))
                tried_set = set(tried)
                next_model = next((m for m in candidates if m not in tried_set), None)
                if next_model:
                    target_model = next_model
                    continue
            if exc.code == 429 and "limit: 0" in last_err_msg.lower():
                tried_str = ", ".join(tried)
                raise GeminiError(
                    f"Free Tier quota limit 0 mila (tried: {tried_str}).\n"
                    "Google AI Studio me is API key/project par Free Tier enabled hai ya billing/quota 0 hai, ye check karein.\n\n"
                    f"Original error: {last_err_msg}"
                ) from exc
            raise GeminiError(last_err_msg) from exc
        except (TimeoutError, socket.timeout) as exc:
            last_err_msg = f"Request timed out ({exc})"
            if not got_chunks and attempt < 7 and is_auto:
                with _model_cache_lock:
                    if _working_model_by_key.get(cache_key) == target_model:
                        _working_model_by_key.pop(cache_key, None)
                candidates = list_compatible_models(clean_key, force_refresh=(attempt == 0))
                tried_set = set(tried)
                next_model = next((m for m in candidates if m not in tried_set), None)
                if next_model:
                    target_model = next_model
                    continue
            raise GeminiError(f"Timeout error: {last_err_msg}") from exc
        except urllib.error.URLError as exc:
            reason_str = str(exc.reason)
            last_err_msg = f"Network error: {exc.reason}"
            if not got_chunks and attempt < 7 and is_auto and "timed out" in reason_str.lower():
                with _model_cache_lock:
                    if _working_model_by_key.get(cache_key) == target_model:
                        _working_model_by_key.pop(cache_key, None)
                candidates = list_compatible_models(clean_key, force_refresh=(attempt == 0))
                tried_set = set(tried)
                next_model = next((m for m in candidates if m not in tried_set), None)
                if next_model:
                    target_model = next_model
                    continue
            raise GeminiError(last_err_msg) from exc

    raise GeminiError(
        f"Tried models ({', '.join(tried)}) par error aaya.\n{last_err_msg}"
    )
