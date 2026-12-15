import json

import pytest

from open_minutes.errors import OpenMinutesError
from open_minutes.glossary import (
    authoritative_terms,
    load_glossary,
    parse_glossary,
    render_repair_log,
    repair_lines,
    repair_segments,
)
from open_minutes.segments import Segment

from .conftest import DEMO


def rules_for(data):
    return parse_glossary(data)


def test_flat_and_structured_forms():
    flat = rules_for({"fern leaf": "Fernleaf", "$comment": "ignored"})
    assert [(r.wrong, r.right) for r in flat] == [("fern leaf", "Fernleaf")]
    structured = rules_for({"rules": [{"wrong": ["post grass", "postgress"], "right": "Postgres"}]})
    assert {r.wrong for r in structured} == {"post grass", "postgress"}


def test_longest_wrong_first():
    rules = rules_for({"rules": [{"wrong": "post", "right": "X"}, {"wrong": "post grass sql", "right": "PostgreSQL"}]})
    assert rules[0].wrong == "post grass sql"


def test_invalid_glossary():
    with pytest.raises(OpenMinutesError):
        parse_glossary({"rules": [{"wrong": "x"}]})
    with pytest.raises(OpenMinutesError):
        parse_glossary(["x"])


def test_case_insensitive_whole_word_with_flexible_spacing():
    rules = rules_for({"fern leaf": "Fernleaf"})
    segments = [Segment("A", 5, 9, "The FERN  LEAF app, not fern leafy or ferns leaf.")]
    repaired, entries = repair_segments(segments, rules)
    assert repaired[0].text == "The Fernleaf app, not fern leafy or ferns leaf."
    assert len(entries) == 1
    entry = entries[0]
    assert (entry.found, entry.replacement, entry.speaker, entry.timestamp) == ("FERN  LEAF", "Fernleaf", "A", 5)
    assert entry.before.endswith("The ") and entry.after.startswith(" app")


def test_case_sensitive_rule_and_already_correct_text_is_not_logged():
    rules = rules_for({"rules": [{"wrong": "Q A", "right": "QA", "case_sensitive": True}, {"wrong": "fernleaf", "right": "Fernleaf"}]})
    repaired, entries = repair_segments([Segment("B", 0, 1, "Q A and q a; Fernleaf stays")], rules)
    assert repaired[0].text == "QA and q a; Fernleaf stays"
    assert [e.found for e in entries] == ["Q A"]


def test_substring_rule_when_whole_word_disabled():
    rules = rules_for({"rules": [{"wrong": "colour", "right": "color", "whole_word": False}]})
    repaired, _ = repair_segments([Segment("A", 0, 1, "colourful")], rules)
    assert repaired[0].text == "colorful"


def test_unicode_word_boundaries():
    rules = rules_for({"cafe": "Café"})
    repaired, entries = repair_segments([Segment("A", 0, 1, "cafeé cafe")], rules)
    assert repaired[0].text == "cafeé Café"
    assert len(entries) == 1


def test_repair_log_is_readable():
    rules = rules_for({"fern leaf": "Fernleaf", "post grass": "Postgres"})
    segments = [Segment("A", 61, 70, "the fern leaf beta"), Segment("B", 3725, 3730, "fern leaf on post grass")]
    _, entries = repair_segments(segments, rules)
    log = render_repair_log(entries, "meeting.m4a")
    assert log.startswith("Glossary repairs for meeting.m4a: 3 replacement(s) across 2 term(s)")
    assert '"fern leaf" -> "Fernleaf" x2' in log
    assert '[00:01:01] Speaker A: "fern leaf" -> "Fernleaf"' in log
    assert "[-post grass-]{+Postgres+}" in log
    assert render_repair_log([]).endswith("no replacements.\n")


def test_repair_lines_for_free_text():
    text, entries = repair_lines("line one\nthe post grass db\n", rules_for({"post grass": "Postgres"}))
    assert text == "line one\nthe Postgres db\n"
    assert entries[0].segment_index == 2
    assert "line 2" in render_repair_log(entries)


def test_demo_glossary_loads_json_and_yaml(tmp_path):
    rules = load_glossary(DEMO / "glossary.json")
    assert "Fernleaf" in authoritative_terms(rules)
    yaml_path = tmp_path / "glossary.yaml"
    yaml_path.write_text("rules:\n  - wrong: [a b test]\n    right: A/B test\n", encoding="utf-8")
    assert [(r.wrong, r.right) for r in load_glossary(yaml_path)] == [("a b test", "A/B test")]
    assert load_glossary(None) == []
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"rules": 3}), encoding="utf-8")
    with pytest.raises(OpenMinutesError):
        load_glossary(bad)
