import json
import os
import time

from open_minutes.cache import (
    cache_variant,
    load_cached_response,
    reference_digest,
    response_cache_path,
    save_cached_response,
)


def test_anonymous_key_is_stable_and_readable(tmp_path):
    path = response_cache_path(tmp_path, "standup", 2)
    assert path == tmp_path / "standup" / "standup.part02.anon.json"


def test_reference_digest_is_order_independent_and_deterministic():
    a = reference_digest(["Alex", "Sam"], ["d1", "d2"])
    b = reference_digest(["Sam", "Alex"], ["d2", "d1"])
    assert a == b
    assert len(a) == 8
    assert a == reference_digest(["Alex", "Sam"], ["d1", "d2"])  # stable across calls


def test_reference_digest_changes_with_names_or_clip_content():
    base = reference_digest(["Alex", "Sam"], ["d1", "d2"])
    assert reference_digest(["Alex", "Kim"], ["d1", "d2"]) != base
    assert reference_digest(["Alex", "Sam"], ["d1", "CHANGED"]) != base
    assert reference_digest(["Alex"], ["d1"]) != base


def test_named_and_anonymous_results_never_share_a_file(tmp_path):
    anon = response_cache_path(tmp_path, "m", 1)
    named = response_cache_path(tmp_path, "m", 1, ["Alex"], ["d1"])
    assert anon != named
    assert ".named-" in named.name


def test_provider_tag_separates_gemini_from_openai():
    assert cache_variant([]) == "anon"
    assert cache_variant([], provider_tag="gemini-gemini-2.5-flash").startswith("gemini-gemini-2-5-flash.")


def test_cache_roundtrip_and_staleness(tmp_path):
    source = tmp_path / "rec.m4a"
    source.write_bytes(b"audio")
    old = time.time() - 100
    os.utime(source, (old, old))
    cache = response_cache_path(tmp_path, "rec", 1)
    save_cached_response(cache, {"segments": [{"speaker": "A", "start": 0, "end": 1, "text": "hi"}]})
    assert load_cached_response(cache, source)["segments"][0]["text"] == "hi"

    # A source recording replaced after the response was cached makes it stale.
    newer = time.time() + 100
    os.utime(source, (newer, newer))
    assert load_cached_response(cache, source) is None


def test_corrupt_cache_is_ignored(tmp_path):
    source = tmp_path / "rec.m4a"
    source.write_bytes(b"audio")
    os.utime(source, (time.time() - 100,) * 2)
    cache = response_cache_path(tmp_path, "rec", 1)
    cache.parent.mkdir(parents=True)
    cache.write_text("{not json", encoding="utf-8")
    assert load_cached_response(cache, source) is None


def test_save_is_atomic_and_handles_pydantic_like_objects(tmp_path):
    class Model:
        def model_dump(self):
            return {"segments": []}

    cache = tmp_path / "x" / "y.json"
    save_cached_response(cache, Model())
    assert json.loads(cache.read_text()) == {"segments": []}
    assert not list(cache.parent.glob("*.tmp"))
