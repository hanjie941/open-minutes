"""Plain-text transcript rendering and parsing."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, datetime

from open_minutes.segments import Segment, format_timestamp

_HEADER = re.compile(r"^\[(\d+):(\d\d):(\d\d) - (\d+):(\d\d):(\d\d)\] Speaker (.+)$")


def render_transcript(
    segments: Sequence[Segment],
    *,
    source_name: str,
    duration_seconds: float,
    model: str,
    encodings: Sequence[str],
    part_offsets: Sequence[float],
    total_parts: int,
    sent_parts: int | None = None,
    covered_seconds: float | None = None,
    hand_named: Sequence[str] = (),
    reference_names: Sequence[str] = (),
    repairs: int = 0,
    generated_at: datetime | None = None,
) -> str:
    """Format segments as a plain-text transcript with a metadata header.

    The header records which attributions came from voice references, which from a person
    listening, and where part boundaries fall, so a reader knows what evidence each
    speaker label carries.
    """
    speakers = sorted({segment.speaker for segment in segments})
    generated = (generated_at or datetime.now(UTC)).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    sent = total_parts if sent_parts is None else sent_parts
    rule = "=" * 80
    lines = [
        rule,
        "MEETING TRANSCRIPT",
        rule,
        f"Source file   : {source_name}",
        f"Duration      : {format_timestamp(duration_seconds)}",
        f"Model         : {model}",
        f"Audio sent as : {', '.join(sorted(set(encodings)))}",
        f"Requests      : {sent}"
        + (f" of {total_parts} parts, covering {format_timestamp(covered_seconds or 0)}" if sent < total_parts else ""),
        f"Generated     : {generated}",
        f"Speakers found: {len(speakers)} ({', '.join(speakers)})",
        f"Segments      : {len(segments)}",
        f"Glossary fixes: {repairs}",
        rule,
        "",
        "NOTE: Timestamps are [start - end] from the beginning of the recording.",
    ]
    if reference_names:
        lines.append(f"NAMED BY VOICE REFERENCE: {', '.join(sorted(set(reference_names)))}.")
    if hand_named:
        lines.extend(
            [
                f"IDENTIFIED BY EAR: {', '.join(sorted(set(hand_named)))}. These names were confirmed",
                "by a person listening to the audio, not by the model.",
            ]
        )
    if total_parts > 1:
        boundaries = ", ".join(
            f"part {index} at {format_timestamp(offset)}" for index, offset in enumerate(part_offsets, start=1)
        )
        lines.extend(
            [
                "",
                f"WARNING: This recording was cut into {total_parts} parts, each sent as its own request,",
                "and the model labels speakers independently in every request. 'A (part 1)' and",
                "'A (part 2)' may or may not be the same person. Name them with a speaker map",
                "(open-minutes extract-clips helps) or supply voice references.",
                f"Part boundaries: {boundaries}.",
            ]
        )
        if sent < total_parts:
            lines.append(f"INCOMPLETE: only {sent} of {total_parts} parts appear below.")
    lines.extend(["", rule, ""])
    lines.append(render_segments(segments))
    return "\n".join(lines)


def render_segments(segments: Sequence[Segment]) -> str:
    """Just the body: ``[HH:MM:SS - HH:MM:SS] Speaker X`` then the text, blank-line separated."""
    out: list[str] = []
    for segment in segments:
        out.append(f"[{format_timestamp(segment.start)} - {format_timestamp(segment.end)}] Speaker {segment.speaker}")
        out.append(segment.text)
        out.append("")
    return "\n".join(out)


def parse_transcript(text: str) -> list[Segment]:
    """Recover segments from a rendered transcript (header is skipped)."""
    segments: list[Segment] = []
    current: tuple[str, float, float] | None = None
    body: list[str] = []

    def flush() -> None:
        if current is not None:
            segments.append(Segment(current[0], current[1], current[2], " ".join(body).strip()))

    for line in text.splitlines():
        match = _HEADER.match(line.strip())
        if match:
            flush()
            g = [int(x) for x in match.groups()[:6]]
            current = (match.group(7), g[0] * 3600 + g[1] * 60 + g[2], g[3] * 3600 + g[4] * 60 + g[5])
            body = []
        elif current is not None and line.strip():
            body.append(line.strip())
    flush()
    return segments
