import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from open_minutes.cli import main
from open_minutes.server import App, make_handler

from .conftest import DEMO, needs_ffmpeg


@needs_ffmpeg
def test_demo_render_and_prompt_offline(tmp_path, capsys):
    profiles = tmp_path / "profiles"
    assert main(["demo", "--example-dir", str(DEMO), "--profiles-dir", str(profiles)]) == 0
    meeting = profiles / "demo" / "meetings" / "demo-meeting"
    transcript = (meeting / "demo-meeting.transcript.txt").read_text(encoding="utf-8")
    assert "Fernleaf" in transcript and "fern leaf" not in transcript
    assert "Speaker Unclear" in transcript
    assert (profiles / "demo" / ".cache" / "demo-meeting" / "clips" / "p1-C.wav").exists()

    (meeting / "speaker-map.json").write_text(json.dumps({"A": "Maya", "B": "Daniel", "C": "Priya"}), encoding="utf-8")
    assert main(["render", "demo-meeting", "--profile", "demo", "--profiles-dir", str(profiles)]) == 0
    assert "Speaker Priya" in (meeting / "demo-meeting.transcript.txt").read_text(encoding="utf-8")

    capsys.readouterr()
    assert main(["prompt", "demo-meeting", "--profile", "demo", "--profiles-dir", str(profiles)]) == 0
    prompt = capsys.readouterr().out
    assert "<system>" in prompt and "# Fernleaf Product Sync - Minutes" in prompt and "Speaker Daniel" in prompt

    assert main(["extract-clips", "demo-meeting", "--profile", "demo", "--profiles-dir", str(profiles), "--json", "--no-suggest"]) == 0
    clips = json.loads(capsys.readouterr().out)["clips"]
    assert [c["label"] for c in clips] == ["A", "B", "C"]
    assert "Fernleaf" in clips[0]["quote"]


@needs_ffmpeg
def test_transcribe_dry_run_validates_without_a_key(tmp_path, capsys):
    profiles = tmp_path / "profiles"
    main(["profile", "init", "demo", "--from", str(DEMO), "--profiles-dir", str(profiles)])
    capsys.readouterr()
    code = main(["transcribe", str(DEMO / "demo-meeting.m4a"), "--profile", "demo", "--profiles-dir", str(profiles), "--dry-run"])
    out = capsys.readouterr().out
    assert code == 0
    assert "using speaker references: Daniel" in out
    assert "estimated $0.01" in out and "Dry run: no API calls made." in out

    code = main(["transcribe", str(DEMO / "demo-meeting.m4a"), "--profile", "demo", "--profiles-dir", str(profiles), "--speaker-refs", "Nobody", "--dry-run"])
    assert code == 1
    assert "No clip" in capsys.readouterr().err


def test_repair_and_export_commands(tmp_path, capsys):
    text = tmp_path / "notes.txt"
    text.write_text("we moved to post grass\n", encoding="utf-8")
    assert main(["repair", str(text), "--glossary", str(DEMO / "glossary.json")]) == 0
    assert (tmp_path / "notes.repaired.txt").read_text(encoding="utf-8") == "we moved to Postgres\n"
    assert "line 1" in (tmp_path / "notes.repair-log.txt").read_text(encoding="utf-8")

    assert main(["export-docx", str(DEMO / "sample" / "demo-meeting.minutes.md"), "-o", str(tmp_path / "m.docx")]) == 0
    assert (tmp_path / "m.docx").stat().st_size > 5000


def test_missing_key_is_a_clear_error(tmp_path, capsys):
    transcript = tmp_path / "x.transcript.txt"
    transcript.write_text("[00:00:00 - 00:00:01] Speaker A\nhi\n", encoding="utf-8")
    assert main(["minutes", str(transcript), "--provider", "anthropic"]) == 1
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


@pytest.fixture
def server(tmp_path):
    app = App(tmp_path / "profiles")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, 0))
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(app, port)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()


def call(base, method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(base + path, data=data, method=method, headers={"X-Open-Minutes": "1", **(headers or {})})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def test_server_profile_flow_and_guards(server):
    status, page = call(server, "GET", "/")
    assert status == 200 and b"open-minutes" in page
    assert call(server, "GET", "/api/status")[0] == 200

    assert call(server, "POST", "/api/profiles", {"name": "team"}, headers={"X-Open-Minutes": ""})[0] == 403
    assert call(server, "GET", "/api/status", headers={"Host": "attacker.example"})[0] == 403

    status, body = call(server, "POST", "/api/profiles", {"name": "team"})
    assert status == 200 and json.loads(body)["name"] == "team"
    status, body = call(server, "PUT", "/api/profiles/team/files/glossary", raw=b'{"rules": [{"wrong": "x", "right": "X"}]}')
    assert status == 200
    assert call(server, "PUT", "/api/profiles/team/files/glossary", raw=b"{broken")[0] == 400
    assert call(server, "PUT", "/api/profiles/team/recordings/..%2F..%2Fescape.m4a", raw=b"x")[0] == 400
    assert call(server, "PUT", "/api/profiles/team/recordings/notes.txt", raw=b"x")[0] == 400


@needs_ffmpeg
def test_server_meeting_view_and_downloads(server, tmp_path):
    profiles = tmp_path / "profiles"
    assert main(["demo", "--example-dir", str(DEMO), "--profiles-dir", str(profiles)]) == 0
    status, body = call(server, "GET", "/api/profiles/demo/meetings/demo-meeting")
    view = json.loads(body)
    assert status == 200 and view["repairs"] == 4 and len(view["clips"]) == 3
    status, wav = call(server, "GET", "/api/profiles/demo/meetings/demo-meeting/clips/p1-A.wav")
    assert status == 200 and wav[:4] == b"RIFF"

    status, body = call(server, "PUT", "/api/profiles/demo/meetings/demo-meeting/speaker-map", {"map": {"A": "Maya", "B": ""}})
    assert json.loads(body)["speaker_map"] == {"A": "Maya"}
    assert "Speaker Maya" in json.loads(body)["transcript"]

    status, body = call(server, "POST", "/api/profiles/demo/meetings/demo-meeting/promote", {"file": "p1-A.wav", "name": "Maya"})
    assert status == 200 and (profiles / "demo" / "speakers" / "Maya.wav").exists()

    minutes = (DEMO / "sample" / "demo-meeting.minutes.md").read_text(encoding="utf-8")
    assert call(server, "PUT", "/api/profiles/demo/meetings/demo-meeting/minutes", {"minutes": minutes})[0] == 200
    status, docx = call(server, "GET", "/api/profiles/demo/meetings/demo-meeting/download/minutes-docx")
    assert status == 200 and docx[:2] == b"PK"
    status, prompt = call(server, "GET", "/api/profiles/demo/meetings/demo-meeting/prompt")
    assert b"Speaker Maya" in prompt

    status, body = call(server, "POST", "/api/profiles/demo/meetings/demo-meeting/minutes", {"provider": "openai"})
    assert status == 400 and b"OPENAI_API_KEY" in body
