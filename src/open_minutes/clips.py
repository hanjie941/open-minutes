"""Voice-id clips: one short WAV per unnamed speaker, for identifying people by ear."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from open_minutes.audio import extract_wav_clip
from open_minutes.embeddings import INSTALL_HINT, Embedder, embeddings_available, suggest_speakers
from open_minutes.engine import MeetingRecord
from open_minutes.errors import OpenMinutesError
from open_minutes.glossary import GlossaryRule, repair_lines
from open_minutes.segments import choose_clip, clip_filename, merge_same_speaker, unnamed_labels

CLIP_INDEX = "clips.json"


@dataclass
class ClipInfo:
    label: str
    file: str
    start: float
    end: float
    quote: str
    talk_seconds: float
    suggestion: str | None = None
    suggestion_score: float | None = None
    suggestion_confident: bool = False


def clips_dir(work_dir: Path, stem: str) -> Path:
    return work_dir / stem / "clips"


def extract_clips(
    record: MeetingRecord,
    work_dir: Path,
    speakers_dir: Path | None = None,
    suggest: bool = True,
    embed: Embedder | None = None,
    force: bool = False,
    rules: Sequence[GlossaryRule] = (),
    log: Callable[[str], None] = print,
) -> list[ClipInfo]:
    """Cut a 6-8 s clip for every unnamed label and, when possible, suggest who it is.

    Clips are cut from the original recording on the merged timeline, so ``p2-A.wav`` holds
    "A (part 2)" exactly where the transcript says they spoke.
    """
    source = Path(record.source)
    if not source.exists():
        raise OpenMinutesError(f"Source recording {source} is missing; clips are cut from it.")

    merged = merge_same_speaker(record.segments)
    folder = clips_dir(work_dir, record.stem)
    folder.mkdir(parents=True, exist_ok=True)

    clips: list[ClipInfo] = []
    for label in unnamed_labels(merged, record.reference_names):
        choice = choose_clip(merged, label)
        if choice is None:
            continue
        path = folder / clip_filename(label)
        if force or not path.exists() or path.stat().st_mtime < source.stat().st_mtime:
            extract_wav_clip(source, choice.start, choice.end - choice.start, path)
        clips.append(
            ClipInfo(
                label=label,
                file=path.name,
                start=round(choice.start, 2),
                end=round(choice.end, 2),
                quote=repair_lines(choice.quote, rules)[0] if rules else choice.quote,
                talk_seconds=round(choice.talk_seconds, 1),
            )
        )

    if suggest and clips and speakers_dir is not None and speakers_dir.is_dir():
        if embed is None and not embeddings_available():
            log(f"    {INSTALL_HINT}")
        else:
            log("    comparing clips with the speaker library on CPU...")
            found = suggest_speakers({c.label: folder / c.file for c in clips}, speakers_dir, embed=embed)
            for clip in clips:
                hit = found.get(clip.label)
                if hit:
                    clip.suggestion, clip.suggestion_score, clip.suggestion_confident = hit.name, hit.score, hit.confident

    (folder / CLIP_INDEX).write_text(
        json.dumps([asdict(c) for c in clips], indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return clips


def suggested_map(clips: list[ClipInfo]) -> dict[str, str]:
    """Only confident suggestions; the rest stay blank for a human to fill in."""
    return {c.label: c.suggestion for c in clips if c.suggestion and c.suggestion_confident}


def promote_clip(clip_path: Path, name: str, speakers_dir: Path) -> Path:
    """Add a verified clip to the speaker library.

    The first clip for a person becomes ``speakers/<Name>.wav`` (sent as an API reference);
    later ones go to ``speakers/<Name>/`` so they improve local matching without pushing the
    library past the four-reference cap.
    """
    cleaned = name.strip()
    if not cleaned or any(ch in cleaned for ch in '/\\:*?"<>|') or cleaned.startswith("."):
        raise OpenMinutesError(f"'{name}' is not usable as a speaker file name")
    if not clip_path.exists():
        raise OpenMinutesError(f"Clip {clip_path} does not exist")
    speakers_dir.mkdir(parents=True, exist_ok=True)
    primary = speakers_dir / f"{cleaned}.wav"
    if not primary.exists():
        shutil.copy2(clip_path, primary)
        return primary
    extra_dir = speakers_dir / cleaned
    extra_dir.mkdir(exist_ok=True)
    base = f"{clip_path.parent.parent.name}-{clip_path.stem}" if clip_path.parent.name == "clips" else clip_path.stem
    target = extra_dir / f"{base}{clip_path.suffix}"
    counter = 2
    while target.exists():
        target = extra_dir / f"{base}-{counter}{clip_path.suffix}"
        counter += 1
    shutil.copy2(clip_path, target)
    return target
