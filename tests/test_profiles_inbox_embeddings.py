import os
import time

import pytest

from open_minutes.clips import ClipInfo, promote_clip, suggested_map
from open_minutes.embeddings import cosine, library_people, suggest_speakers
from open_minutes.errors import OpenMinutesError
from open_minutes.inbox import InboxState, run_inbox
from open_minutes.profiles import init_profile, list_profiles, load_profile, resolve_profiles_dir

from .conftest import DEMO, make_tone, needs_ffmpeg


def test_profiles_dir_resolution(tmp_path, monkeypatch):
    assert resolve_profiles_dir(tmp_path / "x") == (tmp_path / "x").resolve()
    monkeypatch.setenv("OPEN_MINUTES_PROFILES_DIR", str(tmp_path / "env"))
    assert resolve_profiles_dir() == (tmp_path / "env").resolve()
    monkeypatch.delenv("OPEN_MINUTES_PROFILES_DIR")
    (tmp_path / "profiles").mkdir()
    assert resolve_profiles_dir(cwd=tmp_path) == (tmp_path / "profiles").resolve()
    assert str(resolve_profiles_dir(cwd=tmp_path / "nowhere")).endswith(os.path.join(".open-minutes", "profiles"))


def test_profile_lifecycle(tmp_path):
    base = tmp_path / "profiles"
    profile = init_profile("team-a", base)
    assert (profile.root / "context.md").exists() and profile.glossary_path.name == "glossary.json"
    assert "## Meeting Details" in profile.template()  # falls back to built-in template
    assert list_profiles(base) == ["team-a"]
    with pytest.raises(OpenMinutesError):
        init_profile("team-a", base)
    with pytest.raises(OpenMinutesError):
        init_profile("../escape", base)
    with pytest.raises(OpenMinutesError, match="not found"):
        load_profile("missing", base)

    demo = init_profile("demo", base, copy_from=DEMO)
    assert demo.template().startswith("# Fernleaf Product Sync")
    assert (demo.speakers_dir / "Daniel.wav").exists()


def test_inbox_needs_explicit_approval(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "call.m4a").write_bytes(b"x")
    old = time.time() - 60
    os.utime(inbox / "call.m4a", (old, old))
    state = InboxState(tmp_path / "state.json")
    processed = []
    logs = []

    import open_minutes.inbox as inbox_module

    class Info:
        duration_seconds = 600.0
        size_bytes = 1_000_000

    original = inbox_module.probe_audio
    inbox_module.probe_audio = lambda path: Info()
    try:
        # Non-interactive with no approval: report only, never spend.
        assert run_inbox(inbox, state, lambda p: (1, 0.06), processed.append, interactive=False, log=logs.append) == 0
        assert processed == [] and "waiting for approval" in logs[-1] and "$0.06" in logs[-1]

        # Interactive "no" leaves it pending; "yes" processes it once.
        assert run_inbox(inbox, state, lambda p: (1, 0.06), processed.append, interactive=True, input_fn=lambda q: "n", log=logs.append) == 0
        assert run_inbox(inbox, state, lambda p: (1, 0.06), processed.append, interactive=True, input_fn=lambda q: "y", log=logs.append) == 1
        assert [p.name for p in processed] == ["call.m4a"]
        assert run_inbox(inbox, state, lambda p: (1, 0.06), processed.append, approve=["call.m4a"], interactive=False, log=logs.append) == 0

        # --approve works without a terminal; skip is remembered.
        (inbox / "second.m4a").write_bytes(b"y")
        (inbox / "third.m4a").write_bytes(b"z")
        for name in ("second.m4a", "third.m4a"):
            os.utime(inbox / name, (old, old))
        assert run_inbox(inbox, state, lambda p: (1, 0.06), processed.append, approve=["second.m4a"], interactive=False, log=logs.append) == 1
        run_inbox(inbox, state, lambda p: (1, 0.06), processed.append, interactive=True, input_fn=lambda q: "s", log=logs.append)
        assert state.status(next(k for k in state.data if k.startswith("third"))) == "skipped"
    finally:
        inbox_module.probe_audio = original


def test_inbox_ignores_files_still_syncing(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "fresh.m4a").write_bytes(b"x")
    processed = []
    run_inbox(inbox, InboxState(tmp_path / "s.json"), lambda p: (1, 0.0), processed.append, approve=["fresh.m4a"], interactive=False, log=lambda m: None)
    assert processed == []


def test_suggest_speakers_with_fake_embedder(tmp_path):
    speakers = tmp_path / "speakers"
    (speakers / "Alex").mkdir(parents=True)
    (speakers / "Alex.wav").write_bytes(b"a")
    (speakers / "Alex" / "extra.wav").write_bytes(b"a2")
    (speakers / "Blake.wav").write_bytes(b"b")
    clips = tmp_path / "clips"
    clips.mkdir()
    for name in ("p1-A.wav", "p1-B.wav", "p1-C.wav"):
        (clips / name).write_bytes(b"c")

    vectors = {
        "Alex.wav": [1.0, 0.0, 0.0], "extra.wav": [0.9, 0.1, 0.0], "Blake.wav": [0.0, 1.0, 0.0],
        "p1-A.wav": [0.95, 0.05, 0.0], "p1-B.wav": [0.3, 0.5, 0.8], "p1-C.wav": [0.0, 0.0, 1.0],
    }
    assert library_people(speakers) == {"Alex": [speakers / "Alex.wav", speakers / "Alex" / "extra.wav"], "Blake": [speakers / "Blake.wav"]}
    found = suggest_speakers({"A": clips / "p1-A.wav", "B": clips / "p1-B.wav", "C": clips / "p1-C.wav"}, speakers, embed=lambda p: vectors[p.name])
    assert found["A"].name == "Alex" and found["A"].confident
    assert found["B"].name == "Blake" and not found["B"].confident
    assert "C" not in found  # below the hint floor: no noise
    assert cosine([1, 0], [0, 1]) == 0


def test_suggested_map_only_keeps_confident():
    clips = [
        ClipInfo("A", "p1-A.wav", 0, 8, "q", 30, "Alex", 0.8, True),
        ClipInfo("B", "p1-B.wav", 0, 8, "q", 30, "Blake", 0.45, False),
    ]
    assert suggested_map(clips) == {"A": "Alex"}


def test_promote_clip(tmp_path):
    clip = tmp_path / ".cache" / "standup" / "clips" / "p1-A.wav"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"wav")
    speakers = tmp_path / "speakers"
    assert promote_clip(clip, "Alex", speakers) == speakers / "Alex.wav"
    assert promote_clip(clip, "Alex", speakers) == speakers / "Alex" / "standup-p1-A.wav"
    assert promote_clip(clip, "Alex", speakers) == speakers / "Alex" / "standup-p1-A-2.wav"
    with pytest.raises(OpenMinutesError):
        promote_clip(clip, "../x", speakers)


@needs_ffmpeg
def test_extract_clips_without_embeddings_extra(tmp_path, monkeypatch):
    import open_minutes.clips as clips_module
    from open_minutes.engine import MeetingRecord
    from open_minutes.segments import Segment

    source = make_tone(tmp_path / "rec.m4a", 20)
    record = MeetingRecord(
        stem="rec", source=str(source), source_name="rec.m4a", duration_seconds=20, provider="openai",
        model="m", total_parts=1, chunks=[], reference_names=["Alex"],
        segments=[Segment("A", 0, 9, "first speaker talks"), Segment("Alex", 9, 12, "named"), Segment("B", 12, 15, "second")],
    )
    speakers = tmp_path / "speakers"
    speakers.mkdir()
    (speakers / "Alex.wav").write_bytes(b"x")
    monkeypatch.setattr(clips_module, "embeddings_available", lambda: False)
    logs = []
    found = clips_module.extract_clips(record, tmp_path / "work", speakers, log=logs.append)
    assert [c.file for c in found] == ["p1-A.wav", "p1-B.wav"]
    assert found[0].end - found[0].start == 8
    assert found[1].end == 16.5  # last speaker: extended only 1.5 s past their run
    assert any("open-minutes[embeddings]" in m for m in logs)
    assert (tmp_path / "work" / "rec" / "clips" / "p1-A.wav").stat().st_size > 200_000
