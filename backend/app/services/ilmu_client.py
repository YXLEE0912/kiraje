"""Reusable ILMU client (OpenAI-compatible API). OWNER: Person A.

Thin wrapper over the official `openai` SDK. Handles JSON mode, image input,
rate-limit retry/backoff and billing errors. Never logs the API key or image data.
"""
from __future__ import annotations

import base64
import json
import logging
import random
import time
from collections.abc import Sequence

from openai import APIStatusError, OpenAI

from app.config import settings

logger = logging.getLogger("kiraje.ilmu")

MAX_ATTEMPTS = 3  # initial call + 2 retries


class IlmuError(Exception):
    """Base class for ILMU client errors."""


class IlmuQuotaError(IlmuError):
    """Token quota exhausted or billing error — never retried."""


class IlmuResponseError(IlmuError):
    """API responded but the payload could not be used (bad JSON etc.)."""


def _data_uri(image_bytes: bytes, mime: str) -> str:
    if not mime:
        raise IlmuError("image mime type is required")
    return f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        # ```json\n{...}\n``` -> {...}
        first_newline = t.find("\n")
        if first_newline != -1:
            t = t[first_newline + 1 :]
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip()


class IlmuClient:
    def __init__(self, api_key: str, base_url: str, timeout: float):
        self._client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
        self.base_url = base_url

    # ------------------------------------------------------------------ public
    def chat_json(
        self,
        system: str,
        user_text: str,
        images: Sequence[tuple[bytes, str]] | None = None,
        model: str | None = None,
    ) -> dict:
        """Chat completion in JSON mode. Returns the parsed dict.

        `images` are (bytes, mime) tuples; converted to base64 data URIs.
        """
        content: list[dict] = [{"type": "text", "text": user_text}]
        for image_bytes, mime in images or []:
            content.append(
                {"type": "image_url", "image_url": {"url": _data_uri(image_bytes, mime), "detail": "auto"}}
            )
        completion = self._request(
            model=model or settings.ilmu_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        raw = completion.choices[0].message.content or ""
        try:
            parsed = json.loads(_strip_fences(raw))
        except json.JSONDecodeError as exc:
            raise IlmuResponseError(f"model returned invalid JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise IlmuResponseError("model returned JSON that is not an object")
        return parsed

    def ocr_text(self, image_bytes: bytes, mime: str) -> str:
        """OCR via the vision fallback model (no JSON mode)."""
        completion = self._request(
            model=settings.ilmu_ocr_fallback_model,
            messages=[
                {"role": "system", "content": "You are an OCR engine. Transcribe all text in the image exactly. Output plain text only."},
                {"role": "user", "content": [
                    {"type": "text", "text": "Transcribe this image."},
                    {"type": "image_url", "image_url": {"url": _data_uri(image_bytes, mime), "detail": "auto"}},
                ]},
            ],
        )
        return (completion.choices[0].message.content or "").strip()

    # ------------------------------------------------------------------ internals
    def _request(self, **kwargs):
        model = kwargs["model"]
        for attempt in range(1, MAX_ATTEMPTS + 1):
            start = time.perf_counter()
            try:
                completion = self._client.chat.completions.create(**kwargs)
            except APIStatusError as exc:
                self._maybe_reraise(exc)
                if attempt == MAX_ATTEMPTS:
                    raise
                self._sleep_backoff(exc, attempt)
                continue
            latency = time.perf_counter() - start
            remaining = getattr(
                getattr(completion, "ratelimit", None) or completion.model_extra.get("ratelimit") if hasattr(completion, "model_extra") else None,
                "remaining_requests",
                None,
            )
            # SDK exposes x-ratelimit headers via completion.ratelimit in recent versions;
            # fall back to raw_response headers when present.
            if remaining is None:
                resp = getattr(completion, "raw_response", None)
                if resp is not None:
                    remaining = resp.headers.get("x-ratelimit-remaining-requests")
            logger.info(
                "ilmu ok model=%s latency=%.2fs remaining=%s", model, latency, remaining
            )
            return completion
        raise IlmuError("unreachable")

    def _maybe_reraise(self, exc: APIStatusError) -> None:
        """Translate billing/quota errors immediately (never retried)."""
        status = exc.status_code
        headers = getattr(exc.response, "headers", {})
        error_code = headers.get("x-ilmu-error-code", "")
        if status == 429 and "token_quota_exhausted" in error_code:
            raise IlmuQuotaError("ILMU token quota exhausted (billing.token_quota_exhausted)") from exc
        if status == 402:
            raise IlmuQuotaError(f"ILMU billing error (HTTP 402): {exc}") from exc

    def _sleep_backoff(self, exc: APIStatusError, attempt: int) -> None:
        status = exc.status_code
        retry_after = getattr(exc.response, "headers", {}).get("Retry-After")
        headers = getattr(exc.response, "headers", {})
        if status == 429 and "token_quota_exhausted" in headers.get("x-ilmu-error-code", ""):
            raise IlmuQuotaError("quota")  # defensive; _maybe_reraise normally catches first
        if status == 429 and retry_after:
            delay = float(retry_after)
        else:
            # exponential backoff with jitter: 1s, 2s (+jitter) ...
            delay = (2 ** (attempt - 1)) + random.uniform(0, 0.5)
        logger.info("ilmu retryable error status=%s attempt=%d sleeping=%.1fs", status, attempt, delay)
        time.sleep(delay)


def get_ilmu_client() -> IlmuClient:
    """FastAPI dependency; override in tests via app.dependency_overrides."""
    return IlmuClient(
        api_key=settings.ilmu_api_key,
        base_url=settings.ilmu_base_url,
        timeout=settings.ilmu_timeout_seconds,
    )
