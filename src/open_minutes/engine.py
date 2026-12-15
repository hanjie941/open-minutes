"""Orchestration: plan, transcribe (with caching), and render a meeting.

A transcribed recording becomes a *meeting folder* holding ``meeting.json``: the cleaned,
rebased segments before any human naming or glossary repair. Every later step (speaker
map, glossary, re-render, minutes) reads that file, so it never costs another API call.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from open_minutes.audio import (
    DEFAULT_CHUNK_SECONDS,
    AudioInfo,
    Chunk,
    cuts_for,
    parse_part_selection,
    prepare_chunks,
)
from open_minutes.cache import load_cached_response, response_cache_path, save_cached_response, to_payload
from open_minutes.errors import TranscriptionError
from open_minutes.glossary import GlossaryRule, RepairEntry, render_repair_log, repair_segments
from open_minutes.providers import Transcriber, estimate_cost
from open_minutes.references import SpeakerReferences
from open_minutes.render import render_transcript
from open_minutes.segments import (
    UNCLEAR_SPEAKER,
    Segment,
    apply_speaker_map,
    count_collapsed_loops,
    extract_segments,
    load_speaker_map,
    merge_same_speaker,
    rebase_segments,
    suppress_artifact_speakers,
)

DEFAULT_CONCURRENCY = 10
MEETING_FILE = "meeting.json"
SPEAKER_MAP_FILE = "speaker-map.json"

Log = Callable[[str], None]


@dataclass(frozen=True)
class PlanRow:
    """Dry-run line for one recording."""

    path: Path
    duration_seconds: float
    size_bytes: int
    parts: int
    cached_parts: int
    billable_seconds: float
    estimated_usd: float


def plan_recording(
    info: AudioInfo,
    work_dir: Path,
    chunk_seconds: float,
    provider: str,
    cache_tag: str,
    references: SpeakerReferences,
) -> PlanRow:
    """Estimate parts and cost for one recording, discounting parts already cached."""
    spans = cuts_for(info, work_dir, chunk_seconds)
    cached = 0
    billable = 0.0
    for index, (_, length) in enumerate(spans, start=1):
        cache_path = response_cache_path(
            work_dir, info.path.stem, index, references.names, references.content_digests, cache_tag
        )
        if load_cached_response(cache_path, info.path) is not None:
            cached += 1
        else:
            billable += length
    return PlanRow(
        path=info.path,
        duration_seconds=info.duration_seconds,
        size_bytes=info.size_bytes,
        parts=len(spans),
        cached_parts=cached,
        billable_seconds=billable,
        estimated_usd=estimate_cost(provider, billable / 60),
    )


@dataclass
class MeetingRecord:
    """Everything needed to re-render a meeting without calling the API."""

    stem: str
    source: str
    source_name: str
    duration_seconds: float
    provider: str
    model: str
    total_parts: int
    chunks: list[dict[str, Any]]
    reference_names: list[str]
    segments: list[Segment]
    folded_labels: int = 0
    collapsed_loops: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["segments"] = [segment.to_dict() for segment in self.segments]
        return data

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> MeetingRecord:
        fields = dict(data)
        fields["segments"] = [Segment.from_dict(item) for item in data.get("segments", [])]
        return cls(**fields)

    def save(self, meeting_dir: Path) -> Path:
        meeting_dir.mkdir(parents=True, exist_ok=True)
        path = meeting_dir / MEETING_FILE
        path.write_text(json.dumps(self.to_json(), indent=2, ensure_ascii=False), encoding="utf-8")
        return path


def load_meeting(meeting_dir: Path) -> MeetingRecord:
    path = meeting_dir / MEETING_FILE
    if not path.exists():
        raise TranscriptionError(f"No {MEETING_FILE} in {meeting_dir}. Run open-minutes transcribe first.")
    return MeetingRecord.from_json(json.loads(path.read_text(encoding="utf-8")))


def transcribe_chunk(
    transcriber: Transcriber,
    info: AudioInfo,
    chunk: Chunk,
    references: SpeakerReferences,
    work_dir: Path,
    ignore_cache: bool,
    log: Log,
) -> Any:
    """Return one part's API response, from cache when possible and from the API otherwise.

    Safe to call from several threads at once: each part reads and writes its own cache file.
    """
    label = f"part {chunk.index}/{chunk.total}: " if chunk.total > 1 else ""
    cache_path = response_cache_path(
        work_dir, info.path.stem, chunk.index, references.names, references.content_digests, transcriber.cache_tag
    )
    if not ignore_cache:
        cached = load_cached_response(cache_path, info.path, chunk.path)
        if cached is not None:
            log(f"    {label}reusing cached response, no charge")
            return cached
    log(f"    {label}transcribing with {transcriber.provider} (this can take several minutes)...")
    response = transcriber.transcribe(chunk.path, references)
    save_cached_response(cache_path, response)
    log(f"    {label}received")
    return to_payload(response)


def segments_from_responses(
    chunks: Sequence[Chunk],
    responses: Sequence[Any],
    reference_names: Sequence[str],
    log: Log,
) -> tuple[list[Segment], int, int]:
    """Clean each part's response, fold phantom labels, and rebase onto one timeline."""
    segments: list[Segment] = []
    folded_total = collapsed_total = 0
    for chunk, response in zip(chunks, responses, strict=True):
        collapsed_total += count_collapsed_loops(response)
        cleaned, folded = suppress_artifact_speakers(extract_segments(response), reference_names)
        part_segments = rebase_segments(cleaned, chunk.span, reference_names)
        if not part_segments:
            raise TranscriptionError(f"the API returned no speech segments for part {chunk.index}")
        if folded:
            label = f"part {chunk.index}/{chunk.total}: " if chunk.total > 1 else ""
            log(f"    {label}folded {folded} negligible speaker label(s) into '{UNCLEAR_SPEAKER}'")
        folded_total += folded
        segments.extend(part_segments)
    return segments, folded_total, collapsed_total


def transcribe_recording(
    info: AudioInfo,
    transcriber: Transcriber,
    references: SpeakerReferences,
    work_dir: Path,
    meeting_dir: Path,
    *,
    chunk_seconds: float = DEFAULT_CHUNK_SECONDS,
    parts: str = "all",
    concurrency: int = DEFAULT_CONCURRENCY,
    ignore_cache: bool = False,
    keep_json: bool = False,
    log: Log = print,
) -> MeetingRecord:
    """Stage, transcribe and clean one recording, then save ``meeting.json``."""
    chunks = prepare_chunks(info, work_dir, chunk_seconds, log)
    total_parts = chunks[0].total
    selected = parse_part_selection(parts, total_parts)
    chunks = [chunk for chunk in chunks if chunk.index in selected]
    if len(chunks) < total_parts:
        log(f"    transcribing parts {', '.join(str(c.index) for c in chunks)} of {total_parts} only")

    started = time.monotonic()
    workers = max(1, min(concurrency, len(chunks)))
    if workers > 1:
        log(f"    running {workers} parts at a time")

    def run(chunk: Chunk) -> Any:
        return transcribe_chunk(transcriber, info, chunk, references, work_dir, ignore_cache, log)

    if workers > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            responses = list(pool.map(run, chunks))
    else:
        responses = [run(chunk) for chunk in chunks]

    segments, folded, collapsed = segments_from_responses(chunks, responses, references.names, log)
    record = MeetingRecord(
        stem=info.path.stem,
        source=str(info.path.resolve()),
        source_name=info.path.name,
        duration_seconds=info.duration_seconds,
        provider=transcriber.provider,
        model=transcriber.cache_tag.split("-", 1)[1],
        total_parts=total_parts,
        chunks=[
            {"index": c.index, "start_offset": c.start_offset, "duration": c.duration, "encoding": c.encoding}
            for c in chunks
        ],
        reference_names=list(references.names),
        segments=segments,
        folded_labels=folded,
        collapsed_loops=collapsed,
    )
    record.save(meeting_dir)
    if keep_json:
        raw_path = meeting_dir / f"{info.path.stem}.diarized.json"
        raw_path.write_text(json.dumps(responses, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"    raw response -> {raw_path}")
    log(f"    transcription finished in {(time.monotonic() - started) / 60:.1f} min")
    return record


@dataclass(frozen=True)
class RenderResult:
    transcript_path: Path
    repair_log_path: Path
    segments: list[Segment]
    repairs: list[RepairEntry]
    unmatched_map_keys: set[str]


def finalize_segments(
    record: MeetingRecord,
    speaker_map: dict[str, str],
    rules: Sequence[GlossaryRule],
) -> tuple[list[Segment], list[RepairEntry], set[str]]:
    """Apply names, merge paragraphs, then repair terminology."""
    named, unmatched = apply_speaker_map(record.segments, speaker_map)
    merged = merge_same_speaker(named)
    repaired, entries = repair_segments(merged, rules)
    return repaired, entries, unmatched


def render_meeting(
    meeting_dir: Path,
    rules: Sequence[GlossaryRule] = (),
    speaker_map_path: Path | None = None,
    log: Log = print,
) -> RenderResult:
    """Re-render a meeting from ``meeting.json`` for free.

    A speaker map passed explicitly is copied into the meeting folder so later re-renders
    (and the local UI) keep using it.
    """
    record = load_meeting(meeting_dir)
    stored_map = meeting_dir / SPEAKER_MAP_FILE
    if speaker_map_path is not None and speaker_map_path.resolve() != stored_map.resolve():
        mapping = load_speaker_map(speaker_map_path)
        stored_map.write_text(json.dumps(mapping, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    mapping = load_speaker_map(stored_map if stored_map.exists() else None)

    segments, entries, unmatched = finalize_segments(record, mapping, rules)
    if unmatched:
        log(f"    WARNING: speaker map has no matching label for {', '.join(sorted(unmatched))}")
    if mapping:
        log(f"    applied {len(mapping)} speaker name(s)")
    if entries:
        log(f"    glossary repaired {len(entries)} term(s)")

    transcript_path = meeting_dir / f"{record.stem}.transcript.txt"
    transcript_path.write_text(
        render_transcript(
            segments,
            source_name=record.source_name,
            duration_seconds=record.duration_seconds,
            model=record.model,
            encodings=[chunk["encoding"] for chunk in record.chunks],
            part_offsets=[chunk["start_offset"] for chunk in record.chunks],
            total_parts=record.total_parts,
            sent_parts=len(record.chunks),
            covered_seconds=sum(chunk["duration"] for chunk in record.chunks),
            hand_named=sorted(set(mapping.values()) - set(record.reference_names)),
            reference_names=record.reference_names,
            repairs=len(entries),
        ),
        encoding="utf-8",
    )
    repair_log_path = meeting_dir / f"{record.stem}.repair-log.txt"
    repair_log_path.write_text(render_repair_log(entries, record.source_name), encoding="utf-8")
    return RenderResult(transcript_path, repair_log_path, segments, entries, unmatched)
