"""Voice reference clips that let the diarize model use real names instead of A/B/C."""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from open_minutes.errors import TranscriptionError

# The API pairs at most this many voice reference clips with a request.
MAX_SPEAKER_REFERENCES = 4

# Windows resolves MIME types through the registry, which varies by machine and can return
# nothing at all. Reference clips are sent as data URLs whose declared type must match the
# bytes, so the mapping is pinned here rather than left to the OS.
REFERENCE_MIME_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".webm": "audio/webm",
}


@dataclass(frozen=True)
class SpeakerReferences:
    """The named voice clips sent with every request for one recording."""

    names: tuple[str, ...] = ()
    data_urls: tuple[str, ...] = ()
    content_digests: tuple[str, ...] = field(default=(), repr=False)

    def __bool__(self) -> bool:
        return bool(self.names)


def library_clips(speakers_dir: Path | None) -> list[Path]:
    """Every usable reference clip in a speaker library, sorted by name."""
    if speakers_dir is None or not speakers_dir.is_dir():
        return []
    return [
        clip
        for clip in sorted(speakers_dir.iterdir())
        if clip.is_file() and not clip.name.startswith(".") and clip.suffix.lower() in REFERENCE_MIME_TYPES
    ]


def build_speaker_references(
    speakers_dir: Path | None,
    selection: Sequence[str] | None = None,
    log: Callable[[str], None] = print,
) -> SpeakerReferences:
    """Load voice reference clips, named after each file stem.

    The API accepts at most four references, each 2-10 seconds long, so a folder holding
    more people than that is a library to choose from rather than a set to send.
    ``selection`` names which of them to use and becomes mandatory once the library
    outgrows the cap: taking four alphabetically would name some attendees and leave the
    rest as anonymous letters, which reads as a different person rather than an omission.

    Raises:
        TranscriptionError: If a requested name has no clip, more than four are asked for,
            or the library holds more than four and no selection was made.
    """
    wanted = {name.strip() for name in selection if name.strip()} if selection else None
    if wanted is not None and len(wanted) > MAX_SPEAKER_REFERENCES:
        raise TranscriptionError(
            f"--speaker-refs lists {len(wanted)} names but the API accepts at most "
            f"{MAX_SPEAKER_REFERENCES}. Name the people whose labels matter most and "
            "identify the rest with --speaker-map."
        )

    clips = library_clips(speakers_dir)
    if wanted is not None:
        missing = wanted - {clip.stem for clip in clips}
        if missing:
            raise TranscriptionError(f"No clip in {speakers_dir} for: {', '.join(sorted(missing))}")
        clips = [clip for clip in clips if clip.stem in wanted]
    elif len(clips) > MAX_SPEAKER_REFERENCES:
        available = [clip.stem for clip in clips]
        raise TranscriptionError(
            f"{speakers_dir} holds {len(clips)} reference clips but the API accepts at most "
            f"{MAX_SPEAKER_REFERENCES} per request. Choosing for you would name some attendees "
            "and leave the others as anonymous letters, so say who is in this meeting: "
            f"--speaker-refs \"{','.join(available[:MAX_SPEAKER_REFERENCES])}\". Identify anyone "
            f"beyond four by ear with --speaker-map. Available: {', '.join(available)}"
        )

    if not clips:
        return SpeakerReferences()

    names: list[str] = []
    urls: list[str] = []
    digests: list[str] = []
    for clip in clips:
        data = clip.read_bytes()
        names.append(clip.stem)
        urls.append(f"data:{REFERENCE_MIME_TYPES[clip.suffix.lower()]};base64,{base64.b64encode(data).decode('ascii')}")
        digests.append(hashlib.sha256(data).hexdigest())
    log(f"    using speaker references: {', '.join(names)}")
    return SpeakerReferences(tuple(names), tuple(urls), tuple(digests))
