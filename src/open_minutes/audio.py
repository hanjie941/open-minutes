"""Probing, planning and staging audio for upload.

The transcription endpoint imposes two separate ceilings: an upload of at most 25 MB, and
a single request of at most ~25 minutes of audio. Re-encoding beats the size ceiling but
not the duration one, so a recording longer than one chunk is cut into equal sequential
parts, each no longer than the chunk cap, and each part is sent as its own request.

Cuts are made by stream copy, leaving the audio bit-for-bit identical, and a part is only
re-encoded to Opus when the copied part still exceeds the upload limit.
"""

from __future__ import annotations

import math
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from open_minutes.errors import TranscriptionError
from open_minutes.segments import ChunkSpan, format_timestamp

# The API rejects uploads over 25 MB. Multipart encoding adds a little overhead on top of
# the raw file, so aim below the ceiling rather than at it.
MAX_UPLOAD_BYTES = 24 * 1024 * 1024

# Opus bitrates (bps) tried highest-first; the first one whose projected size fits is used.
# 24 kbps mono Opus is transparent enough for speech recognition; 12 kbps is the floor
# before accuracy starts to suffer noticeably.
BITRATE_LADDER = (24_000, 20_000, 16_000, 12_000)

# The transcription models resample to 16 kHz internally, so encoding above that is waste.
TARGET_SAMPLE_RATE = 16_000

# The diarize model rejects a request carrying more than ~25 minutes of audio. Cut at 20 to
# leave headroom, since the server measures decoded duration rather than the container's
# advertised one and the two can disagree by a few seconds.
DEFAULT_CHUNK_SECONDS = 1200.0

# A staged part is the same cut when its duration is within this of the planned length.
# Stream copy lands on an audio frame (~23 ms for AAC), so the tolerance only absorbs that
# rounding. A part left over from an older unequal cut is far outside it and is recut.
STAGED_SPAN_TOLERANCE_SECONDS = 1.0

AUDIO_SUFFIXES = frozenset(
    {".m4a", ".mp3", ".mp4", ".wav", ".webm", ".ogg", ".oga", ".opus", ".flac", ".aac", ".mpeg", ".mpga", ".amr", ".3gp"}
)

Log = Callable[[str], None]


def _print(message: str) -> None:
    print(message, flush=True)


@dataclass(frozen=True)
class AudioInfo:
    """Probed properties of a source recording."""

    path: Path
    duration_seconds: float
    size_bytes: int


@dataclass(frozen=True)
class Chunk:
    """One upload-sized slice of a recording, ready to send as a single request."""

    path: Path
    index: int
    total: int
    start_offset: float
    duration: float
    encoding: str

    @property
    def span(self) -> ChunkSpan:
        return ChunkSpan(index=self.index, total=self.total, start_offset=self.start_offset)


def require_executable(name: str) -> str:
    """Return the full path to a required external executable."""
    resolved = shutil.which(name)
    if resolved is None:
        raise TranscriptionError(
            f"'{name}' was not found on PATH. Install FFmpeg (https://ffmpeg.org/download.html; "
            "macOS: brew install ffmpeg, Windows: winget install Gyan.FFmpeg, "
            "Debian/Ubuntu: sudo apt install ffmpeg) and reopen the terminal."
        )
    return resolved


def _run(args: list[str], what: str) -> None:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise TranscriptionError(f"{what}: {result.stderr.strip()}")


def probe_audio(path: Path) -> AudioInfo:
    """Read duration and size from a media file using ffprobe."""
    ffprobe = require_executable("ffprobe")
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise TranscriptionError(f"ffprobe failed for {path.name}: {result.stderr.strip()}")
    raw = result.stdout.strip()
    try:
        duration = float(raw)
    except ValueError as exc:
        raise TranscriptionError(f"Could not read duration for {path.name}: '{raw}'") from exc
    return AudioInfo(path=path, duration_seconds=duration, size_bytes=path.stat().st_size)


def choose_bitrate(duration_seconds: float) -> int:
    """Pick the highest Opus bitrate whose projected file size stays under the upload cap."""
    for bitrate in BITRATE_LADDER:
        if duration_seconds * bitrate / 8 < MAX_UPLOAD_BYTES:
            return bitrate
    return BITRATE_LADDER[-1]


def plan_cuts(duration_seconds: float, chunk_seconds: float) -> list[tuple[float, float]]:
    """Divide a duration into equal (start, length) spans of at most ``chunk_seconds``.

    The part count is the smallest that keeps every span inside the cap, and the
    duration is shared across them. A remainder is spread over every part instead of
    being left as a short final one. The last span absorbs any floating-point residue
    so the parts cover the recording exactly.
    """
    if duration_seconds <= 0:
        return []
    if chunk_seconds <= 0:
        raise TranscriptionError("Chunk length must be greater than zero.")
    if duration_seconds <= chunk_seconds:
        return [(0.0, duration_seconds)]

    # The epsilon keeps an exact multiple (2400 / 1200) from becoming an extra part
    # when the division is a hair over an integer.
    count = math.ceil(duration_seconds / chunk_seconds - 1e-9)
    length = duration_seconds / count
    spans: list[tuple[float, float]] = []
    start = 0.0
    for index in range(count):
        span_length = duration_seconds - start if index == count - 1 else length
        spans.append((start, span_length))
        start += span_length
    return spans


def recording_dir(work_dir: Path, stem: str) -> Path:
    """Per-recording scratch folder holding staged parts, cached responses and clips."""
    return work_dir / stem


def staged_part_path(info: AudioInfo, work_dir: Path, index: int) -> Path | None:
    """Return the staged file for one part, whether it was stream-copied or re-encoded."""
    stem = f"{info.path.stem}.part{index:02d}"
    names = [f"{stem}{info.path.suffix}"]
    names.extend(f"{stem}.{bitrate // 1000}k.webm" for bitrate in BITRATE_LADDER)
    for name in names:
        candidate = recording_dir(work_dir, info.path.stem) / name
        if candidate.exists():
            return candidate
    return None


def spans_from_staged(info: AudioInfo, work_dir: Path) -> list[tuple[float, float]] | None:
    """Recover (start, length) spans from staged parts that already cover this recording.

    A recording that was already cut keeps those boundaries: the cached API response for
    each part belongs to that audio, so re-planning would miss the cache and pay again.
    Returns None when nothing is staged or the parts on disk do not add up.
    """
    lengths: list[float] = []
    index = 1
    while True:
        path = staged_part_path(info, work_dir, index)
        if path is None:
            break
        try:
            lengths.append(probe_audio(path).duration_seconds)
        except TranscriptionError:
            return None
        index += 1

    if len(lengths) < 2:
        return None
    if abs(sum(lengths) - info.duration_seconds) > STAGED_SPAN_TOLERANCE_SECONDS:
        return None

    spans: list[tuple[float, float]] = []
    start = 0.0
    for length in lengths:
        spans.append((start, length))
        start += length
    return spans


def cuts_for(info: AudioInfo, work_dir: Path, chunk_seconds: float) -> list[tuple[float, float]]:
    """Return the spans to stage, reusing a complete existing cut when one is on disk."""
    existing = spans_from_staged(info, work_dir)
    if existing is not None:
        return existing
    return plan_cuts(info.duration_seconds, chunk_seconds)


def parse_part_selection(spec: str, total: int) -> set[int]:
    """Turn a spec such as 'all', '1', '1,3' or '2-4' into the part numbers to send."""
    cleaned = spec.strip().lower()
    if cleaned in ("", "all"):
        return set(range(1, total + 1))

    selected: set[int] = set()
    for piece in cleaned.split(","):
        piece = piece.strip()
        if not piece:
            continue
        try:
            if "-" in piece:
                low_text, high_text = piece.split("-", 1)
                low, high = int(low_text), int(high_text)
            else:
                low = high = int(piece)
        except ValueError as exc:
            raise TranscriptionError(f"Could not read --parts value '{spec}'") from exc
        if low < 1 or high > total or low > high:
            raise TranscriptionError(f"--parts '{piece}' is outside the available range 1-{total}")
        selected.update(range(low, high + 1))

    if not selected:
        raise TranscriptionError(f"--parts '{spec}' selected nothing")
    return selected


def cut_chunk(info: AudioInfo, start: float, length: float, output_path: Path) -> None:
    """Extract one span of a recording without re-encoding it.

    Seeking on the input side (``-ss`` before ``-i``) is fast and, for a stream copy,
    accurate to within a single audio frame.
    """
    ffmpeg = require_executable("ffmpeg")
    _run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(info.path),
         "-vn", "-c:a", "copy", str(output_path)],
        f"ffmpeg failed to cut {info.path.name}",
    )


def encode_chunk(info: AudioInfo, start: float, length: float, output_path: Path, bitrate: int) -> None:
    """Re-encode one span of a recording to mono 16 kHz Opus at a given bitrate."""
    ffmpeg = require_executable("ffmpeg")
    _run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(info.path),
         "-vn", "-ac", "1", "-ar", str(TARGET_SAMPLE_RATE),
         "-c:a", "libopus", "-b:a", str(bitrate), "-application", "voip", str(output_path)],
        f"ffmpeg failed to encode {info.path.name}",
    )


def extract_wav_clip(source: Path, start: float, length: float, output_path: Path) -> None:
    """Cut a decode-accurate mono 16 kHz WAV clip.

    ``-ss`` after ``-i`` decodes from the start and discards up to the seek point, so the
    clip begins on the exact sample rather than the nearest keyframe. Clips are seconds
    long, so the slower seek is irrelevant and accuracy is what a listener needs.
    """
    ffmpeg = require_executable("ffmpeg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
         "-i", str(source), "-ss", f"{start:.3f}", "-t", f"{length:.3f}",
         "-vn", "-ac", "1", "-ar", str(TARGET_SAMPLE_RATE), "-c:a", "pcm_s16le", str(output_path)],
        f"ffmpeg failed to extract a clip from {source.name}",
    )


def _reuse_staged(info: AudioInfo, candidate: Path, length: float) -> int | None:
    """Return the size of a usable staged file, or None if it must be produced again."""
    if not candidate.exists():
        return None
    if candidate.stat().st_mtime < info.path.stat().st_mtime:
        return None
    size = candidate.stat().st_size
    if size == 0 or size >= MAX_UPLOAD_BYTES:
        return None
    try:
        staged_duration = probe_audio(candidate).duration_seconds
    except TranscriptionError:
        return None
    if abs(staged_duration - length) > STAGED_SPAN_TOLERANCE_SECONDS:
        return None
    return size


def prepare_chunks(
    info: AudioInfo,
    work_dir: Path,
    chunk_seconds: float,
    log: Log = _print,
) -> list[Chunk]:
    """Stage a recording as one or more files, each small enough and short enough to send.

    A recording that already fits both limits is used as-is, with no intermediate file.
    Otherwise it is cut by stream copy, and any part that still exceeds the upload cap is
    re-encoded down the bitrate ladder until it fits.
    """
    existing = spans_from_staged(info, work_dir)
    spans = existing if existing is not None else plan_cuts(info.duration_seconds, chunk_seconds)

    if len(spans) == 1 and info.size_bytes < MAX_UPLOAD_BYTES:
        return [Chunk(info.path, 1, 1, 0.0, info.duration_seconds, "original, unmodified")]

    recording_dir(work_dir, info.path.stem).mkdir(parents=True, exist_ok=True)
    total = len(spans)
    if total > 1:
        detail = (
            f"reusing {total} previously cut parts"
            if existing is not None
            else f"splitting into {total} equal parts of {spans[0][1] / 60:.1f} min"
        )
        log(f"    {detail} (diarization labels do not carry across parts)")

    return [
        _prepare_one_chunk(info, work_dir, start, length, index, total, log)
        for index, (start, length) in enumerate(spans, start=1)
    ]


def _prepare_one_chunk(
    info: AudioInfo,
    work_dir: Path,
    start: float,
    length: float,
    index: int,
    total: int,
    log: Log,
) -> Chunk:
    """Stage a single part, preferring an untouched stream copy over a re-encode."""
    folder = recording_dir(work_dir, info.path.stem)
    stem = f"{info.path.stem}.part{index:02d}"
    copy_path = folder / f"{stem}{info.path.suffix}"
    label = f"part {index}/{total}"

    size = _reuse_staged(info, copy_path, length)
    if size is None:
        log(f"    {label}: cutting {format_timestamp(length)} by stream copy...")
        cut_chunk(info, start, length, copy_path)
        size = copy_path.stat().st_size if copy_path.stat().st_size < MAX_UPLOAD_BYTES else None
        if size is None:
            copy_path.unlink(missing_ok=True)

    if size is not None:
        log(f"    {label}: {format_size(size)}")
        return Chunk(copy_path, index, total, start, length, "stream copy, original quality")

    start_index = BITRATE_LADDER.index(choose_bitrate(length))
    for bitrate in BITRATE_LADDER[start_index:]:
        encoded_path = folder / f"{stem}.{bitrate // 1000}k.webm"
        size = _reuse_staged(info, encoded_path, length)
        if size is None:
            log(f"    {label}: too large to copy, encoding at {bitrate // 1000} kbps Opus...")
            encode_chunk(info, start, length, encoded_path, bitrate)
            size = encoded_path.stat().st_size
            if size >= MAX_UPLOAD_BYTES:
                encoded_path.unlink(missing_ok=True)
                continue
        log(f"    {label}: {format_size(size)}")
        return Chunk(
            encoded_path, index, total, start, length,
            f"{bitrate // 1000} kbps mono Opus @ {TARGET_SAMPLE_RATE // 1000} kHz",
        )

    raise TranscriptionError(
        f"{info.path.name} {label} still exceeds {format_size(MAX_UPLOAD_BYTES)} at the "
        "lowest bitrate. Re-run with a smaller --chunk-minutes."
    )


def format_size(num_bytes: float) -> str:
    """Render a byte count as megabytes."""
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def collect_inputs(target: Path) -> list[Path]:
    """Resolve a file or folder argument into a sorted list of audio files."""
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted(
            p for p in target.iterdir()
            if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES and not p.name.startswith(".")
        )
    raise TranscriptionError(f"Input path does not exist: {target}")
