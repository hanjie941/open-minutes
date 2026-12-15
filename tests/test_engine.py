"""Pipeline tests with real ffmpeg staging and a fake transcriber (no network)."""

import json
import threading

import pytest

from open_minutes.audio import probe_audio, spans_from_staged
from open_minutes.engine import load_meeting, plan_recording, render_meeting, transcribe_recording
from open_minutes.errors import TranscriptionError
from open_minutes.glossary import parse_glossary
from open_minutes.references import MAX_SPEAKER_REFERENCES, SpeakerReferences, build_speaker_references

from .conftest import make_tone, needs_ffmpeg


class FakeTranscriber:
    provider = "openai"
    cache_tag = "openai-gpt-4o-transcribe-diarize"

    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()

    def transcribe(self, audio_path, references):
        with self.lock:
            self.calls.append(audio_path.name)
        return {
            "segments": [
                {"speaker": "A", "start": 0.0, "end": 6.0, "text": "we use post grass " + "um " * 10},
                {"speaker": "B", "start": 6.5, "end": 12.0, "text": "agreed"},
                {"speaker": "Z", "start": 12.0, "end": 12.4, "text": "hm"},
                {"speaker": "A", "start": 12.5, "end": 14.0, "text": "next item"},
            ]
        }


@needs_ffmpeg
def test_multi_part_transcription_rebases_caches_and_renders(tmp_path):
    source = make_tone(tmp_path / "standup.m4a", 30)
    info = probe_audio(source)
    work, meeting = tmp_path / ".work", tmp_path / "meetings" / "standup"
    fake = FakeTranscriber()
    logs = []

    record = transcribe_recording(info, fake, SpeakerReferences(), work, meeting, chunk_seconds=12, concurrency=3, log=logs.append)

    assert record.total_parts == 3
    assert sorted(fake.calls) == ["standup.part01.m4a", "standup.part02.m4a", "standup.part03.m4a"]
    offsets = [c["start_offset"] for c in record.chunks]
    assert offsets == pytest.approx([0, 10, 20], abs=0.2)
    labels = {s.speaker for s in record.segments}
    assert labels == {"A (part 1)", "B (part 1)", "A (part 2)", "B (part 2)", "A (part 3)", "B (part 3)", "Unclear"}
    part2 = [s for s in record.segments if s.speaker == "B (part 2)"][0]
    assert part2.start == pytest.approx(16.5, abs=0.2)
    assert record.folded_labels == 3 and record.collapsed_loops == 3
    assert (meeting / "meeting.json").exists()

    # Second run: every part comes from cache, nothing is re-sent.
    again = FakeTranscriber()
    reused = transcribe_recording(info, again, SpeakerReferences(), work, meeting, chunk_seconds=12, log=logs.append)
    assert again.calls == []
    assert spans_from_staged(info, work) is not None

    # Dry run sees the cached parts and estimates zero cost.
    row = plan_recording(info, work, 12, "openai", fake.cache_tag, SpeakerReferences())
    assert (row.parts, row.cached_parts, row.estimated_usd) == (3, 3, 0)

    # Named references are a different cache variant: nothing reused.
    named = SpeakerReferences(("Alex",), ("data:audio/wav;base64,AA==",), ("d1",))
    row = plan_recording(info, work, 12, "openai", fake.cache_tag, named)
    assert row.cached_parts == 0 and row.estimated_usd > 0

    # Re-render with a speaker map and glossary, for free.
    (meeting / "map.json").write_text(json.dumps({"A (part 1)": "Jordan", "A (part 2)": "Jordan", "Nope": "X"}), encoding="utf-8")
    result = render_meeting(meeting, parse_glossary({"post grass": "Postgres"}), meeting / "map.json", log=logs.append)
    text = result.transcript_path.read_text(encoding="utf-8")
    assert "Speaker Jordan" in text and "Postgres" in text and "post grass" not in text
    assert "um um um um" not in text
    assert "IDENTIFIED BY EAR: Jordan" in text
    assert "cut into 3 parts" in text
    assert result.unmatched_map_keys == {"Nope"}
    assert len(result.repairs) == 3
    assert (meeting / "speaker-map.json").exists()
    assert load_meeting(meeting).segments == reused.segments
    assert [s.text for s in reused.segments] == [s.text for s in record.segments]


@needs_ffmpeg
def test_single_small_file_is_sent_unmodified(tmp_path):
    source = make_tone(tmp_path / "short.m4a", 5)
    fake = FakeTranscriber()
    record = transcribe_recording(probe_audio(source), fake, SpeakerReferences(), tmp_path / "w", tmp_path / "m", log=lambda m: None)
    assert fake.calls == ["short.m4a"]
    assert record.chunks[0]["encoding"] == "original, unmodified"
    assert record.segments[0].speaker == "A"  # single part: no "(part 1)" suffix


@needs_ffmpeg
def test_parts_selection_only_sends_chosen_parts(tmp_path):
    source = make_tone(tmp_path / "long.m4a", 30)
    fake = FakeTranscriber()
    record = transcribe_recording(
        probe_audio(source), fake, SpeakerReferences(), tmp_path / "w", tmp_path / "m", chunk_seconds=12, parts="2", log=lambda m: None
    )
    assert fake.calls == ["long.part02.m4a"]
    assert len(record.chunks) == 1 and record.total_parts == 3


def test_speaker_reference_validation(tmp_path):
    speakers = tmp_path / "speakers"
    speakers.mkdir()
    for name in ("Alex", "Blake", "Casey", "Drew", "Emery"):
        (speakers / f"{name}.wav").write_bytes(b"RIFF")
    (speakers / "notes.txt").write_text("ignored")

    with pytest.raises(TranscriptionError, match="at most 4 per request"):
        build_speaker_references(speakers, log=lambda m: None)
    with pytest.raises(TranscriptionError, match="No clip"):
        build_speaker_references(speakers, ["Alex", "Nobody"], log=lambda m: None)
    with pytest.raises(TranscriptionError, match="at most"):
        build_speaker_references(speakers, ["Alex", "Blake", "Casey", "Drew", "Emery"], log=lambda m: None)

    refs = build_speaker_references(speakers, ["Casey", "Alex"], log=lambda m: None)
    assert refs.names == ("Alex", "Casey")
    assert refs.data_urls[0].startswith("data:audio/wav;base64,")
    assert len(refs.content_digests) == 2 <= MAX_SPEAKER_REFERENCES
    assert not build_speaker_references(None)
