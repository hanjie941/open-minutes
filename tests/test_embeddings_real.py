"""Runs only where the optional embeddings extra is installed (downloads ~80 MB once)."""

import pytest

from open_minutes.embeddings import embeddings_available, suggest_speakers

from .conftest import DEMO, needs_ffmpeg


@needs_ffmpeg
@pytest.mark.skipif(not embeddings_available(), reason='needs pip install "open-minutes[embeddings]"')
def test_demo_clip_matches_its_reference_voice(tmp_path):
    from open_minutes.audio import extract_wav_clip

    source = DEMO / "demo-meeting.m4a"
    clips = {}
    for label, (start, length) in {"A": (0.0, 8.0), "B": (10.1, 6.0), "C": (22.6, 6.3)}.items():
        clips[label] = tmp_path / f"p1-{label}.wav"
        extract_wav_clip(source, start, length, clips[label])
    found = suggest_speakers(clips, DEMO / "speakers")
    assert found["B"].name == "Daniel" and found["B"].confident
    assert all(not found[label].confident for label in ("A", "C") if label in found)
