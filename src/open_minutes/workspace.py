"""Resolve where a run reads its profile data from and writes its outputs to."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from open_minutes.audio import AudioInfo, probe_audio
from open_minutes.engine import (
    MeetingRecord,
    PlanRow,
    RenderResult,
    plan_recording,
    render_meeting,
    transcribe_recording,
)
from open_minutes.glossary import GlossaryRule, load_glossary
from open_minutes.profiles import Profile, default_template, load_profile
from open_minutes.providers import make_transcriber, transcriber_cache_tag
from open_minutes.references import SpeakerReferences, build_speaker_references

DEFAULT_OUTPUT_DIR = Path("minutes-output")
DEFAULT_WORK_DIR = Path(".work")


@dataclass(frozen=True)
class Workspace:
    profile: Profile | None
    meetings_dir: Path
    work_dir: Path
    speakers_dir: Path | None
    glossary_path: Path | None
    template_path: Path | None
    context_path: Path | None

    def meeting_dir(self, stem: str) -> Path:
        return self.meetings_dir / stem

    def rules(self) -> list[GlossaryRule]:
        return load_glossary(self.glossary_path)

    def template(self) -> str:
        if self.template_path is not None and self.template_path.exists():
            return self.template_path.read_text(encoding="utf-8")
        return default_template()

    def context(self) -> str:
        if self.context_path is not None and self.context_path.exists():
            return self.context_path.read_text(encoding="utf-8")
        return ""

    def references(self, selection: list[str] | None, log: Callable[[str], None] = print) -> SpeakerReferences:
        return build_speaker_references(self.speakers_dir, selection, log)


def make_workspace(
    profile: str | None = None,
    profiles_dir: Path | str | None = None,
    output_dir: Path | None = None,
    work_dir: Path | None = None,
    speakers_dir: Path | None = None,
    glossary: Path | None = None,
    template: Path | None = None,
    context: Path | None = None,
) -> Workspace:
    """Explicit flags win; a profile fills in the rest; otherwise local defaults."""
    loaded = load_profile(profile, profiles_dir) if profile else None
    return Workspace(
        profile=loaded,
        meetings_dir=output_dir or (loaded.meetings_dir if loaded else DEFAULT_OUTPUT_DIR),
        work_dir=work_dir or (loaded.cache_dir if loaded else DEFAULT_WORK_DIR),
        speakers_dir=speakers_dir or (loaded.speakers_dir if loaded else None),
        glossary_path=glossary or (loaded.glossary_path if loaded else None),
        template_path=template or (loaded.template_path if loaded else None),
        context_path=context or (loaded.context_path if loaded else None),
    )


def dry_run(
    workspace: Workspace,
    paths: list[Path],
    provider: str,
    model: str | None,
    chunk_seconds: float,
    references: SpeakerReferences,
) -> list[PlanRow]:
    tag = transcriber_cache_tag(provider, model)
    return [
        plan_recording(probe_audio(path), workspace.work_dir, chunk_seconds, provider, tag, references)
        for path in paths
    ]


def transcribe_and_render(
    workspace: Workspace,
    info: AudioInfo,
    provider: str,
    api_key: str | None,
    model: str | None,
    references: SpeakerReferences,
    *,
    chunk_seconds: float,
    parts: str = "all",
    concurrency: int = 10,
    ignore_cache: bool = False,
    keep_json: bool = False,
    speaker_map: Path | None = None,
    repair: bool = True,
    log: Callable[[str], None] = print,
) -> tuple[MeetingRecord, RenderResult]:
    transcriber = make_transcriber(provider, api_key, model, log)
    meeting_dir = workspace.meeting_dir(info.path.stem)
    record = transcribe_recording(
        info, transcriber, references, workspace.work_dir, meeting_dir,
        chunk_seconds=chunk_seconds, parts=parts, concurrency=concurrency,
        ignore_cache=ignore_cache, keep_json=keep_json, log=log,
    )
    result = render_meeting(meeting_dir, workspace.rules() if repair else [], speaker_map, log)
    return record, result
