import json

import pytest

from open_minutes.errors import OpenMinutesError
from open_minutes.segments import (
    UNCLEAR_SPEAKER,
    ChunkSpan,
    Segment,
    apply_speaker_map,
    choose_clip,
    clip_filename,
    collapse_repeated_tokens,
    count_collapsed_loops,
    extract_segments,
    format_timestamp,
    load_speaker_map,
    merge_same_speaker,
    rebase_segments,
    split_part_label,
    suppress_artifact_speakers,
    unnamed_labels,
)


def seg(speaker, start, end, text="words"):
    return Segment(speaker, start, end, text)


class TestCollapse:
    def test_degenerate_loop_is_capped_at_three(self):
        assert collapse_repeated_tokens("so " + "um " * 200 + "anyway") == "so um um um anyway"

    def test_deliberate_repetition_survives(self):
        assert collapse_repeated_tokens("no no no") == "no no no"

    def test_case_insensitive_and_whitespace_normalised(self):
        assert collapse_repeated_tokens("Uh  uh UH uh\nuh ok") == "Uh uh UH ok"

    def test_extract_segments_collapses_and_drops_empty(self):
        response = {
            "segments": [
                {"speaker": "A", "start": 0, "end": 1, "text": " yeah yeah yeah yeah yeah "},
                {"speaker": "B", "start": 1, "end": 2, "text": "   "},
                {"speaker": None, "start": 2, "end": 3, "text": "hi"},
            ]
        }
        segments = extract_segments(response)
        assert [s.text for s in segments] == ["yeah yeah yeah", "hi"]
        assert segments[1].speaker == "Unknown"
        assert count_collapsed_loops(response) == 1

    def test_extract_segments_accepts_attribute_objects(self):
        class Raw:
            speaker, start, end, text = "A", 1.0, 2.0, "hello"

        class Response:
            segments = [Raw()]

        assert extract_segments(Response()) == [Segment("A", 1.0, 2.0, "hello")]


class TestPhantomFolding:
    def test_labels_under_five_seconds_fold_into_unclear(self):
        segments = [seg("A", 0, 30), seg("D", 30, 31, "yeah"), seg("B", 31, 60), seg("E", 60, 62)]
        folded, count = suppress_artifact_speakers(segments, protected=[])
        assert count == 2
        assert [s.speaker for s in folded] == ["A", UNCLEAR_SPEAKER, "B", UNCLEAR_SPEAKER]
        assert folded[1].text == "yeah"  # words are kept, only the attribution is dropped

    def test_talk_time_is_summed_across_segments(self):
        segments = [seg("C", 0, 3), seg("A", 3, 30), seg("C", 30, 33)]
        _, count = suppress_artifact_speakers(segments, protected=[])
        assert count == 0

    def test_reference_names_are_never_folded(self):
        segments = [seg("Alex", 0, 1), seg("A", 1, 30)]
        folded, count = suppress_artifact_speakers(segments, protected=["Alex"])
        assert count == 0
        assert folded[0].speaker == "Alex"


class TestRebase:
    def test_single_part_is_untouched(self):
        segments = [seg("A", 1, 2)]
        assert rebase_segments(segments, ChunkSpan(1, 1, 0.0), []) == segments

    def test_offsets_added_and_anonymous_labels_namespaced(self):
        segments = [seg("A", 1.5, 4.0), seg("Alex", 5.0, 6.0), seg(UNCLEAR_SPEAKER, 7, 8)]
        rebased = rebase_segments(segments, ChunkSpan(index=2, total=3, start_offset=1200.0), ["Alex"])
        assert rebased[0] == Segment("A (part 2)", 1201.5, 1204.0, "words")
        assert rebased[1].speaker == "Alex"
        assert rebased[1].start == 1205.0
        assert rebased[2].speaker == UNCLEAR_SPEAKER

    def test_part_label_helpers(self):
        assert split_part_label("A (part 12)") == (12, "A")
        assert split_part_label("B") == (1, "B")
        assert clip_filename("A (part 2)") == "p2-A.wav"
        assert clip_filename("speaker 1") == "p1-speaker_1.wav"


class TestMergeAndMap:
    def test_merge_joins_close_same_speaker_segments(self):
        merged = merge_same_speaker([seg("A", 0, 2, "one"), seg("A", 4, 5, "two"), seg("A", 9, 10, "three"), seg("B", 10, 11)])
        assert [(s.speaker, s.text) for s in merged] == [("A", "one two"), ("A", "three"), ("B", "words")]
        assert merged[0].end == 5

    def test_apply_speaker_map_and_report_unmatched(self):
        segments = [seg("A (part 1)", 0, 1), seg("B (part 2)", 1, 2)]
        renamed, unmatched = apply_speaker_map(segments, {"A (part 1)": "Jordan", "Z": "Typo"})
        assert [s.speaker for s in renamed] == ["Jordan", "B (part 2)"]
        assert unmatched == {"Z"}

    def test_map_then_merge_unifies_drifted_labels(self):
        segments = [seg("A (part 1)", 0, 10, "end of part one"), seg("C (part 2)", 11, 20, "start of part two")]
        renamed, _ = apply_speaker_map(segments, {"A (part 1)": "Jordan", "C (part 2)": "Jordan"})
        merged = merge_same_speaker(renamed)
        assert len(merged) == 1 and merged[0].speaker == "Jordan"

    def test_load_speaker_map(self, tmp_path):
        path = tmp_path / "map.json"
        path.write_text(json.dumps({"A": "Jordan", "B": "  ", "$comment": "x"}), encoding="utf-8")
        assert load_speaker_map(path) == {"A": "Jordan"}
        assert load_speaker_map(None) == {}
        path.write_text("[1,2]", encoding="utf-8")
        with pytest.raises(OpenMinutesError):
            load_speaker_map(path)


class TestClipChoice:
    def test_longest_run_capped_at_eight_seconds(self):
        segments = [seg("A", 0, 3, "short"), seg("B", 3, 6), seg("A", 10, 25, "long run")]
        choice = choose_clip(segments, "A")
        assert (choice.start, choice.end, choice.quote) == (10, 18, "long run")
        assert choice.talk_seconds == 18

    def test_short_run_extends_only_into_silence(self):
        segments = [seg("A", 0, 4, "brief"), seg("B", 5, 20)]
        choice = choose_clip(segments, "A")
        assert choice.end == 5  # stops where B starts, never across them

    def test_short_run_extends_to_minimum_when_room(self):
        choice = choose_clip([seg("A", 0, 4), seg("B", 12, 20)], "A")
        assert choice.end == 6

    def test_quote_truncated_and_missing_label(self):
        choice = choose_clip([seg("A", 0, 10, "x" * 500)], "A")
        assert len(choice.quote) == 220 and choice.quote.endswith("…")
        assert choose_clip([seg("A", 0, 1)], "Z") is None

    def test_unnamed_labels_skip_references_and_unclear(self):
        segments = [seg("B", 0, 1), seg("Alex", 1, 2), seg(UNCLEAR_SPEAKER, 2, 3), seg("A", 3, 4), seg("B", 4, 5)]
        assert unnamed_labels(segments, ["Alex"]) == ["B", "A"]


def test_format_timestamp():
    assert format_timestamp(0) == "00:00:00"
    assert format_timestamp(3725.6) == "01:02:06"
