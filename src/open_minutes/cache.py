"""Per-part response cache.

Every part costs money, so a run that dies on part 5 must not throw away parts 1-4, and
renaming speakers or fixing the glossary must never require paying again.

A cache file is named ``<stem>.part<NN>.<variant>.json`` inside the recording's work folder.
The variant encodes everything that changes what the API returns for the same audio:

* the provider and model, since their labels and timestamps differ;
* the speaker references, because supplying names changes the labels that come back. An
  anonymous result must never be served to a run that supplied names. The digest covers
  each reference's name *and* clip bytes, sorted, so the key is stable across machines and
  argument order but a re-recorded clip is treated as a new request.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

DEFAULT_PROVIDER_TAG = "openai-gpt-4o-transcribe-diarize"


def reference_digest(names: Sequence[str], content_digests: Sequence[str] = ()) -> str:
    """Order-independent 8-hex digest of a set of speaker references."""
    if content_digests and len(content_digests) != len(names):
        raise ValueError("content_digests must align with names")
    pairs = sorted(
        f"{name}\x1f{content_digests[i] if content_digests else ''}" for i, name in enumerate(names)
    )
    return hashlib.sha1("\x00".join(pairs).encode("utf-8")).hexdigest()[:8]


def cache_variant(
    names: Sequence[str],
    content_digests: Sequence[str] = (),
    provider_tag: str = DEFAULT_PROVIDER_TAG,
) -> str:
    """The filename variant for a provider + speaker-reference combination."""
    refs = f"named-{reference_digest(names, content_digests)}" if names else "anon"
    if provider_tag == DEFAULT_PROVIDER_TAG:
        return refs
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in provider_tag)
    return f"{safe}.{refs}"


def response_cache_path(
    work_dir: Path,
    stem: str,
    part_index: int,
    names: Sequence[str] = (),
    content_digests: Sequence[str] = (),
    provider_tag: str = DEFAULT_PROVIDER_TAG,
) -> Path:
    """Locate the cache file holding one part's raw API response."""
    variant = cache_variant(names, content_digests, provider_tag)
    return work_dir / stem / f"{stem}.part{part_index:02d}.{variant}.json"


def load_cached_response(cache_path: Path, source: Path, staged: Path | None = None) -> Any | None:
    """Return a cached response, or None if it is absent, stale, or unreadable.

    A response belongs to the staged part that was uploaded. Recutting that part, or
    replacing the source recording, makes it stale because its timestamps are measured from
    different audio.
    """
    if not cache_path.exists():
        return None
    mtime = cache_path.stat().st_mtime
    if source.exists() and mtime < source.stat().st_mtime:
        return None
    if staged is not None and staged.exists() and staged != source and mtime < staged.stat().st_mtime:
        return None
    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def to_payload(response: Any) -> Any:
    """Reduce an API response to plain JSON-serialisable data."""
    return response.model_dump() if hasattr(response, "model_dump") else response


def save_cached_response(cache_path: Path, response: Any) -> None:
    """Persist one part's response atomically so a crash never leaves a half-written file."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
    tmp.write_text(json.dumps(to_payload(response), indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(cache_path)
