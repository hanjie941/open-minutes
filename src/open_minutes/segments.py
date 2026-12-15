"""Pure transformations on diarized speech segments.

Nothing here touches the network or the filesystem beyond reading a speaker map, so every
step of turning raw API output into a readable transcript can be unit-tested.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from open_minutes.errors import OpenMinutesError

# Consecutive segments from one speaker are merged into a single paragraph unless the
# silence between them is long enough to read as a genuine break in the conversation.
SPEAKER_MERGE_GAP_SECONDS = 3.0

# ASR models occasionally fall into a decoding loop and emit one filler word hundreds of
# times. Runs longer than this are collapsed, which is enough to keep a deliberate "no no
# no" intact while removing the degenerate output.
MAX_TOKEN_REPEATS = 3

# Diarization sprays a handful of phantom labels across a long recording, each holding a
# stray word or two. Below this much speech in a part, a label is treated as noise: the
# words are kept, but attributing them to an invented speaker would be a fabrication.
ARTIFACT_SPEAKER_SECONDS = 5.0
UNCLEAR_SPEAKER = "Unclear"

# Voice-id clips: long enough for a person to recognise a voice, short enough that the
# stretch is very likely one continuous speaker.
CLIP_MIN_SECONDS = 6.0
CLIP_MAX_SECONDS = 8.0
QUOTE_MAX_CHARS = 220

_PART_LABEL = re.compile(r"^(?P<label>.+) \(part (?P<part>\d+)\)$")


@dataclass(frozen=True)
class Segment:
    """A contiguous stretch of speech attributed to one speaker."""

    speaker: str
    start: float
    end: float
    text: str

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Segment:
        return cls(
            speaker=str(data["speaker"]),
            start=float(data["start"]),
            end=float(data["end"]),
            text=str(data["text"]),
        )


@dataclass(frozen=True)
class ChunkSpan:
    """Where one transcribed part sits within the whole recording."""

    index: int
    total: int
    start_offset: float


@dataclass(frozen=True)
class ClipChoice:
    """The stretch of a speaker's audio chosen for identifying them by ear."""

    label: str
    start: float
    end: float
    quote: str
    talk_seconds: float


def format_timestamp(seconds: float) -> str:
    """Render a number of seconds as HH:MM:SS."""
    total = int(round(seconds))
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"


def _get(obj: Any, key: str) -> Any:
    """Read a field from either a dict or an object with attributes."""
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def collapse_repeated_tokens(text: str, max_repeats: int = MAX_TOKEN_REPEATS) -> str:
    """Shorten a degenerate run of one repeated word to at most ``max_repeats`` copies.

    A stuck decoder can emit "uh" two hundred times inside a single second. Collapsing
    rather than discarding keeps any real words that share the segment.
    """
    kept: list[str] = []
    run = 0
    for word in text.split():
        if kept and word.lower() == kept[-1].lower():
            run += 1
            if run >= max_repeats:
                continue
        else:
            run = 0
        kept.append(word)
    return " ".join(kept)


def extract_segments(response: Any) -> list[Segment]:
    """Normalise a diarized response (pydantic model or plain dict) into Segments."""
    segments: list[Segment] = []
    for raw in _get(response, "segments") or []:
        text = collapse_repeated_tokens((_get(raw, "text") or "").strip())
        if not text:
            continue
        segments.append(
            Segment(
                speaker=str(_get(raw, "speaker") or "Unknown"),
                start=float(_get(raw, "start") or 0.0),
                end=float(_get(raw, "end") or 0.0),
                text=text,
            )
        )
    return segments


def count_collapsed_loops(response: Any) -> int:
    """How many raw segments contained a repetition loop that collapsing shortened."""
    count = 0
    for raw in _get(response, "segments") or []:
        text = (_get(raw, "text") or "").strip()
        if text and collapse_repeated_tokens(text) != " ".join(text.split()):
            count += 1
    return count


def suppress_artifact_speakers(
    segments: Sequence[Segment],
    protected: Iterable[str],
    threshold_seconds: float = ARTIFACT_SPEAKER_SECONDS,
) -> tuple[list[Segment], int]:
    """Reassign labels holding negligible speech to a single ``Unclear`` label.

    Speakers named from a voice reference are never suppressed: their identity is known
    independently of how much they happen to say in one part.

    Returns:
        The relabelled segments and the number of labels that were folded away.
    """
    talk_time: dict[str, float] = {}
    for segment in segments:
        talk_time[segment.speaker] = talk_time.get(segment.speaker, 0.0) + segment.duration

    known = set(protected)
    artifacts = {
        speaker
        for speaker, seconds in talk_time.items()
        if speaker not in known and speaker != UNCLEAR_SPEAKER and seconds < threshold_seconds
    }
    if not artifacts:
        return list(segments), 0

    relabelled = [
        Segment(
            speaker=UNCLEAR_SPEAKER if segment.speaker in artifacts else segment.speaker,
            start=segment.start,
            end=segment.end,
            text=segment.text,
        )
        for segment in segments
    ]
    return relabelled, len(artifacts)


def rebase_segments(
    segments: Iterable[Segment],
    chunk: ChunkSpan,
    known_names: Iterable[str],
) -> list[Segment]:
    """Move a part's segments onto the timeline of the whole recording.

    Timestamps come back relative to the uploaded part, so the part's offset is added to
    each. Anonymous labels are also qualified with the part number, because diarization
    only guarantees that "A" means one person within a single request. Names that came
    from a voice reference are left alone, since those do hold across requests.
    """
    if chunk.total == 1:
        return list(segments)

    known = set(known_names) | {UNCLEAR_SPEAKER}
    rebased: list[Segment] = []
    for segment in segments:
        speaker = segment.speaker
        if speaker not in known:
            speaker = f"{speaker} (part {chunk.index})"
        rebased.append(
            Segment(
                speaker=speaker,
                start=segment.start + chunk.start_offset,
                end=segment.end + chunk.start_offset,
                text=segment.text,
            )
        )
    return rebased


def merge_same_speaker(
    segments: Iterable[Segment], gap_seconds: float = SPEAKER_MERGE_GAP_SECONDS
) -> list[Segment]:
    """Join back-to-back segments from one speaker into readable paragraphs."""
    merged: list[Segment] = []
    for segment in segments:
        if (
            merged
            and merged[-1].speaker == segment.speaker
            and segment.start - merged[-1].end <= gap_seconds
        ):
            previous = merged[-1]
            merged[-1] = Segment(
                speaker=previous.speaker,
                start=previous.start,
                end=segment.end,
                text=f"{previous.text} {segment.text}",
            )
        else:
            merged.append(segment)
    return merged


def load_speaker_map(path: Path | None) -> dict[str, str]:
    """Load a mapping from transcript speaker label to real name.

    Keys are the labels exactly as they appear in a transcript, such as ``"A (part 2)"``.
    Empty values are ignored so a half-filled map from the UI is still valid.

    Raises:
        OpenMinutesError: If the file cannot be read or is not a flat object.
    """
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OpenMinutesError(f"Could not read speaker map {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise OpenMinutesError(f"Speaker map {path} must be an object of label -> name")
    return {
        str(key): str(value).strip()
        for key, value in data.items()
        if not str(key).startswith("$") and str(value).strip()
    }


def apply_speaker_map(
    segments: Sequence[Segment],
    mapping: Mapping[str, str],
) -> tuple[list[Segment], set[str]]:
    """Rename speakers according to a hand-verified mapping.

    Returns:
        The renamed segments, and the set of mapping keys that matched no label, which
        usually means a typo or a label that shifted after a re-transcription.
    """
    if not mapping:
        return list(segments), set()
    seen = {segment.speaker for segment in segments}
    renamed = [
        Segment(
            speaker=mapping.get(segment.speaker, segment.speaker),
            start=segment.start,
            end=segment.end,
            text=segment.text,
        )
        for segment in segments
    ]
    return renamed, set(mapping) - seen


def split_part_label(label: str) -> tuple[int, str]:
    """Split ``"A (part 2)"`` into ``(2, "A")``; an unqualified label is part 1."""
    match = _PART_LABEL.match(label)
    if match:
        return int(match.group("part")), match.group("label")
    return 1, label


def clip_filename(label: str) -> str:
    """File name for a speaker's voice-id clip, e.g. ``p2-A.wav``."""
    part, bare = split_part_label(label)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", bare).strip("_") or "speaker"
    return f"p{part}-{safe}.wav"


def unnamed_labels(segments: Sequence[Segment], known_names: Iterable[str]) -> list[str]:
    """Labels still needing a human to name them, in order of first appearance."""
    known = set(known_names) | {UNCLEAR_SPEAKER}
    seen: list[str] = []
    for segment in segments:
        if segment.speaker not in known and segment.speaker not in seen:
            seen.append(segment.speaker)
    return seen


def choose_clip(segments: Sequence[Segment], label: str) -> ClipChoice | None:
    """Pick a continuous 6-8 s stretch of one speaker for identifying them by ear.

    The longest merged run of the speaker is the stretch least likely to overlap anyone
    else. A run shorter than the minimum is extended only into the silence before the next
    speaker starts, never across them.
    """
    ordered = sorted(segments, key=lambda s: s.start)
    own = [s for s in ordered if s.speaker == label]
    if not own:
        return None
    best = max(own, key=lambda s: s.duration)
    length = min(CLIP_MAX_SECONDS, best.duration)
    if best.duration < CLIP_MIN_SECONDS:
        later_other = [s.start for s in ordered if s.speaker != label and s.start >= best.end]
        ceiling = (later_other[0] - best.start) if later_other else best.duration + 1.5
        length = max(best.duration, min(CLIP_MIN_SECONDS, ceiling))
    quote = best.text if len(best.text) <= QUOTE_MAX_CHARS else best.text[: QUOTE_MAX_CHARS - 1].rstrip() + "…"
    return ClipChoice(
        label=label,
        start=best.start,
        end=best.start + length,
        quote=quote,
        talk_seconds=sum(s.duration for s in own),
    )
