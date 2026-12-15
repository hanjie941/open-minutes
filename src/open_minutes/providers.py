"""BYOK API clients: diarized transcription (OpenAI, Gemini) and text generation
(OpenAI, Anthropic, Gemini).

Anthropic and Gemini are called over plain HTTPS with ``httpx`` so the base install stays
small; OpenAI uses its SDK because the diarize endpoint needs its multipart handling.
"""

from __future__ import annotations

import base64
import json
import os
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx

from open_minutes.errors import OpenMinutesError, TranscriptionError
from open_minutes.references import SpeakerReferences

OPENAI_DIARIZE_MODEL = "gpt-4o-transcribe-diarize"
GEMINI_TRANSCRIBE_MODEL = "gemini-2.5-flash"

# USD per audio minute, used only for --dry-run estimates. Gemini bills audio by token;
# this is a conservative per-minute approximation for flash models.
USD_PER_MINUTE = {"openai": 0.006, "gemini": 0.0025}

# A two-hour upload plus server-side transcription can legitimately run for many minutes.
REQUEST_TIMEOUT_SECONDS = 3600.0
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 5.0

# Gemini accepts at most ~20 MB of inline data per request; larger parts go through the
# Files API.
GEMINI_INLINE_LIMIT_BYTES = 18 * 1024 * 1024

GEMINI_API = "https://generativelanguage.googleapis.com"

DEFAULT_MINUTES_MODELS = {
    "openai": "gpt-4.1",
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini-2.5-pro",
}

API_KEY_ENV = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
}

AUDIO_MIME_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".webm": "audio/webm",
}


class RetryableError(Exception):
    """A transient failure (network, rate limit, server error) worth retrying."""


def resolve_api_key(provider: str, explicit: str | None = None) -> str:
    """Return the key from an explicit flag or the provider's environment variables."""
    if explicit:
        return explicit
    for name in API_KEY_ENV[provider]:
        value = os.environ.get(name)
        if value:
            return value
    names = " or ".join(API_KEY_ENV[provider])
    raise OpenMinutesError(
        f"No {provider} API key. Set {names} (for example in a .env file), pass --api-key, "
        "or enter it under 'API keys' in the local UI."
    )


def with_retries(
    action: Callable[[], Any],
    what: str,
    log: Callable[[str], None] = print,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Run ``action`` with exponential backoff on RetryableError (5 s, 10 s, ...)."""
    last: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return action()
        except RetryableError as exc:
            last = exc
            if attempt == MAX_ATTEMPTS:
                break
            backoff = BACKOFF_BASE_SECONDS * 2 ** (attempt - 1)
            log(f"    {what}: attempt {attempt} failed ({exc}); retrying in {backoff:.0f}s")
            sleep(backoff)
    raise TranscriptionError(f"{what} failed after {MAX_ATTEMPTS} attempts: {last}")


def _raise_for_http(response: httpx.Response, what: str) -> None:
    if response.status_code == 429 or response.status_code >= 500:
        raise RetryableError(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        try:
            detail = response.json().get("error", {})
            message = detail.get("message") if isinstance(detail, dict) else str(detail)
        except ValueError:
            message = response.text[:500]
        raise OpenMinutesError(f"{what} was rejected with HTTP {response.status_code}: {message}")


class Transcriber(Protocol):
    provider: str
    cache_tag: str

    def transcribe(self, audio_path: Path, references: SpeakerReferences) -> Any: ...


@dataclass
class OpenAITranscriber:
    """``gpt-4o-transcribe-diarize`` with ``diarized_json`` output."""

    api_key: str | None
    model: str = OPENAI_DIARIZE_MODEL
    log: Callable[[str], None] = print
    provider: str = "openai"

    @property
    def cache_tag(self) -> str:
        return f"openai-{self.model}"

    def transcribe(self, audio_path: Path, references: SpeakerReferences) -> Any:
        """Send one audio file to the diarizing transcription model.

        ``chunking_strategy='auto'`` is required by the diarize model for anything longer
        than 30 seconds; the server uses voice activity detection to find split points
        while keeping speaker identity consistent across the request.
        """
        from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

        client = OpenAI(api_key=resolve_api_key(self.provider, self.api_key))
        extra_body: dict[str, Any] = {}
        if references:
            extra_body["known_speaker_names"] = list(references.names)
            extra_body["known_speaker_references"] = list(references.data_urls)

        def call() -> Any:
            try:
                with audio_path.open("rb") as handle:
                    return client.audio.transcriptions.create(
                        file=handle,
                        model=self.model,
                        response_format="diarized_json",  # type: ignore[arg-type]
                        chunking_strategy="auto",
                        timeout=REQUEST_TIMEOUT_SECONDS,
                        extra_body=extra_body or None,
                    )
            except (APIConnectionError, RateLimitError) as exc:
                raise RetryableError(type(exc).__name__) from exc
            except APIStatusError as exc:
                if exc.status_code >= 500:
                    raise RetryableError(f"HTTP {exc.status_code}") from exc
                # A 4xx means the request itself is wrong, so retrying will not help.
                raise TranscriptionError(
                    f"API rejected {audio_path.name} with HTTP {exc.status_code}: {exc.message}"
                ) from exc

        return with_retries(call, audio_path.name, self.log)


GEMINI_DIARIZE_PROMPT = """Transcribe this meeting recording verbatim with speaker diarization.

Rules:
- Label speakers "A", "B", "C", ... in order of first appearance. Use the same label for the
  same voice throughout.{known}
- Start a new segment whenever the speaker changes or after a pause of more than ~2 seconds.
- "start" and "end" are seconds from the beginning of this audio, as decimal numbers.
- Transcribe exactly what is said. Do not summarise, translate, correct grammar or add text.
- Return JSON only, matching the schema."""

GEMINI_SEGMENT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "segments": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "speaker": {"type": "STRING"},
                    "start": {"type": "NUMBER"},
                    "end": {"type": "NUMBER"},
                    "text": {"type": "STRING"},
                },
                "required": ["speaker", "start", "end", "text"],
            },
        }
    },
    "required": ["segments"],
}


@dataclass
class GeminiTranscriber:
    """Gemini audio understanding prompted for diarized JSON segments.

    Gemini does not diarize natively the way the OpenAI diarize model does, so its labels
    are less reliable; the output is normalised to the same ``{"segments": [...]}`` shape so
    every downstream step is shared.
    """

    api_key: str | None
    model: str = GEMINI_TRANSCRIBE_MODEL
    log: Callable[[str], None] = print
    provider: str = "gemini"

    @property
    def cache_tag(self) -> str:
        return f"gemini-{self.model}"

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": resolve_api_key(self.provider, self.api_key)}

    def _audio_part(self, client: httpx.Client, audio_path: Path) -> dict[str, Any]:
        mime = AUDIO_MIME_TYPES.get(audio_path.suffix.lower(), "application/octet-stream")
        data = audio_path.read_bytes()
        if len(data) <= GEMINI_INLINE_LIMIT_BYTES:
            return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode("ascii")}}

        start = client.post(
            f"{GEMINI_API}/upload/v1beta/files",
            headers={
                **self._headers(),
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(len(data)),
                "X-Goog-Upload-Header-Content-Type": mime,
            },
            json={"file": {"display_name": audio_path.name}},
        )
        _raise_for_http(start, f"Starting Gemini upload of {audio_path.name}")
        upload_url = start.headers.get("x-goog-upload-url")
        if not upload_url:
            raise TranscriptionError("Gemini did not return an upload URL")
        response = client.post(
            upload_url,
            headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
            content=data,
        )
        _raise_for_http(response, f"Uploading {audio_path.name} to Gemini")
        file_info = response.json().get("file", {})
        name, uri = file_info.get("name"), file_info.get("uri")
        if not name or not uri:
            raise TranscriptionError(f"Gemini upload of {audio_path.name} returned no file URI")
        for _ in range(60):
            if file_info.get("state", "ACTIVE") == "ACTIVE":
                break
            time.sleep(2)
            status = client.get(f"{GEMINI_API}/v1beta/{name}", headers=self._headers())
            _raise_for_http(status, "Checking Gemini file status")
            file_info = status.json()
        return {"file_data": {"mime_type": mime, "file_uri": uri}}

    def transcribe(self, audio_path: Path, references: SpeakerReferences) -> Any:
        known = ""
        if references:
            known = (
                "\n- These people are known to attend: "
                + ", ".join(references.names)
                + ". Only use a real name if a voice sample below clearly matches."
            )

        def call() -> Any:
            with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as client:
                try:
                    parts: list[dict[str, Any]] = [{"text": GEMINI_DIARIZE_PROMPT.format(known=known)}]
                    for name, url in zip(references.names, references.data_urls, strict=True):
                        mime, encoded = url[5:].split(";base64,", 1)
                        parts.append({"text": f"Voice sample for {name}:"})
                        parts.append({"inline_data": {"mime_type": mime, "data": encoded}})
                    parts.append({"text": "Meeting recording:"})
                    parts.append(self._audio_part(client, audio_path))
                    response = client.post(
                        f"{GEMINI_API}/v1beta/models/{self.model}:generateContent",
                        headers=self._headers(),
                        json={
                            "contents": [{"role": "user", "parts": parts}],
                            "generationConfig": {
                                "temperature": 0,
                                "responseMimeType": "application/json",
                                "responseSchema": GEMINI_SEGMENT_SCHEMA,
                            },
                        },
                    )
                except httpx.TransportError as exc:
                    raise RetryableError(type(exc).__name__) from exc
                _raise_for_http(response, f"Gemini transcription of {audio_path.name}")
                return parse_gemini_segments(response.json())

        return with_retries(call, audio_path.name, self.log)


def gemini_text(payload: dict[str, Any]) -> str:
    """Concatenate the text parts of the first Gemini candidate."""
    candidates = payload.get("candidates") or []
    if not candidates:
        reason = (payload.get("promptFeedback") or {}).get("blockReason", "no candidates returned")
        raise OpenMinutesError(f"Gemini returned no output: {reason}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(part.get("text", "") for part in parts)


def parse_gemini_segments(payload: dict[str, Any]) -> dict[str, Any]:
    """Turn a Gemini JSON-mode response into the OpenAI ``diarized_json`` shape."""
    text = gemini_text(payload).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise TranscriptionError(f"Gemini returned malformed JSON: {exc}") from exc
    segments = data.get("segments", []) if isinstance(data, dict) else data
    return {
        "segments": [
            {
                "speaker": str(item.get("speaker", "Unknown")),
                "start": float(item.get("start", 0.0)),
                "end": float(item.get("end", 0.0)),
                "text": str(item.get("text", "")),
            }
            for item in segments
            if isinstance(item, dict)
        ]
    }


def make_transcriber(
    provider: str,
    api_key: str | None,
    model: str | None = None,
    log: Callable[[str], None] = print,
) -> Transcriber:
    """Build a transcriber; the key is resolved on first upload, so cached runs need none."""
    if provider == "openai":
        return OpenAITranscriber(api_key=api_key, model=model or OPENAI_DIARIZE_MODEL, log=log)
    if provider == "gemini":
        return GeminiTranscriber(api_key=api_key, model=model or GEMINI_TRANSCRIBE_MODEL, log=log)
    raise OpenMinutesError(f"Unknown transcription provider '{provider}' (use openai or gemini)")


def transcriber_cache_tag(provider: str, model: str | None) -> str:
    """Cache tag for a provider without constructing a client (needs no API key)."""
    if provider == "openai":
        return f"openai-{model or OPENAI_DIARIZE_MODEL}"
    if provider == "gemini":
        return f"gemini-{model or GEMINI_TRANSCRIBE_MODEL}"
    raise OpenMinutesError(f"Unknown transcription provider '{provider}' (use openai or gemini)")


def generate_text(
    provider: str,
    system: str,
    user: str,
    api_key: str | None = None,
    model: str | None = None,
    max_tokens: int = 8000,
    temperature: float = 0.2,
    log: Callable[[str], None] = print,
) -> str:
    """One-shot chat completion against OpenAI, Anthropic or Gemini."""
    if provider not in DEFAULT_MINUTES_MODELS:
        raise OpenMinutesError(f"Unknown provider '{provider}' (use openai, anthropic or gemini)")
    key = resolve_api_key(provider, api_key)
    model = model or DEFAULT_MINUTES_MODELS[provider]

    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {key}"}
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        # Reasoning models reject a temperature parameter.
        if not model.startswith(("o1", "o3", "o4", "gpt-5")):
            body["temperature"] = temperature
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
    else:
        url = f"{GEMINI_API}/v1beta/models/{model}:generateContent"
        headers = {"x-goog-api-key": key}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens * 2},
        }

    def call() -> str:
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=600.0)
        except httpx.TransportError as exc:
            raise RetryableError(type(exc).__name__) from exc
        _raise_for_http(response, f"{provider} ({model})")
        payload = response.json()
        if provider == "openai":
            return payload["choices"][0]["message"]["content"] or ""
        if provider == "anthropic":
            return "".join(block.get("text", "") for block in payload.get("content", []))
        return gemini_text(payload)

    return with_retries(call, f"{provider} minutes generation", log)


def estimate_cost(provider: str, minutes: float) -> float:
    return minutes * USD_PER_MINUTE.get(provider, USD_PER_MINUTE["openai"])


def list_providers() -> Sequence[str]:
    return tuple(DEFAULT_MINUTES_MODELS)
