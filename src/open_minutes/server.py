"""Local browser UI: ``open-minutes ui``.

A dependency-free JSON API over the same functions the CLI uses, plus one static page. It
binds to localhost and is meant for one person on their own machine. API keys typed into
the page are held only in memory for the job that needs them.
"""

from __future__ import annotations

import json
import mimetypes
import re
import threading
import traceback
import uuid
import webbrowser
from collections.abc import Callable
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from open_minutes import __version__
from open_minutes.audio import AUDIO_SUFFIXES, DEFAULT_CHUNK_SECONDS, probe_audio
from open_minutes.clips import CLIP_INDEX, ClipInfo, clips_dir, extract_clips, promote_clip
from open_minutes.embeddings import embeddings_available, library_people
from open_minutes.engine import SPEAKER_MAP_FILE, load_meeting, render_meeting
from open_minutes.errors import OpenMinutesError
from open_minutes.glossary import parse_glossary
from open_minutes.minutes import build_user_prompt, generate_minutes, inputs_from_transcript, system_prompt
from open_minutes.profiles import (
    Profile,
    default_template,
    init_profile,
    list_profiles,
    load_profile,
    resolve_profiles_dir,
)
from open_minutes.providers import API_KEY_ENV, DEFAULT_MINUTES_MODELS, resolve_api_key
from open_minutes.references import SpeakerReferences
from open_minutes.segments import load_speaker_map
from open_minutes.workspace import dry_run, make_workspace, transcribe_and_render

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
_SAFE_FILE = re.compile(r"^[^/\\:*?\"<>|\x00]{1,200}$")
CSRF_HEADER = "X-Open-Minutes"


class Jobs:
    """Background jobs (transcription, minutes) with a polled log."""

    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start(self, action: Callable[[Callable[[str], None]], Any]) -> str:
        job_id = uuid.uuid4().hex[:12]
        job: dict[str, Any] = {"status": "running", "log": [], "result": None, "error": None}
        with self._lock:
            self._jobs[job_id] = job

        def log(message: str) -> None:
            with self._lock:
                job["log"].append(message.rstrip())

        def run() -> None:
            try:
                result = action(log)
                with self._lock:
                    job["result"], job["status"] = result, "done"
            except OpenMinutesError as exc:
                with self._lock:
                    job["error"], job["status"] = str(exc), "error"
            except Exception as exc:  # surfaced to the page rather than lost in a thread
                traceback.print_exc()
                with self._lock:
                    job["error"], job["status"] = f"{type(exc).__name__}: {exc}", "error"

        threading.Thread(target=run, daemon=True).start()
        return job_id

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return json.loads(json.dumps(job)) if job else None


def _safe_file(name: str) -> str:
    name = unquote(name)
    if not _SAFE_FILE.match(name) or name.startswith(".") or name in ("..",):
        raise OpenMinutesError(f"Invalid file name '{name}'")
    return name


def _recordings_dir(profile: Profile) -> Path:
    return profile.root / "recordings"


class App:
    def __init__(self, profiles_dir: Path | None):
        self.profiles_dir = resolve_profiles_dir(profiles_dir)
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self.jobs = Jobs()

    def profile(self, name: str) -> Profile:
        return load_profile(name, self.profiles_dir)

    def workspace(self, name: str):  # type: ignore[no-untyped-def]
        return make_workspace(profile=name, profiles_dir=self.profiles_dir)

    # ------------------------------------------------------------ views

    def status(self) -> dict[str, Any]:
        import os

        return {
            "version": __version__,
            "profiles_dir": str(self.profiles_dir),
            "embeddings": embeddings_available(),
            "models": DEFAULT_MINUTES_MODELS,
            "env_keys": {p: any(os.environ.get(n) for n in names) for p, names in API_KEY_ENV.items()},
        }

    def profile_view(self, name: str) -> dict[str, Any]:
        profile = self.profile(name)
        glossary_path = profile.glossary_path
        recordings = []
        if _recordings_dir(profile).is_dir():
            for path in sorted(_recordings_dir(profile).iterdir()):
                if path.is_file() and path.suffix.lower() in AUDIO_SUFFIXES:
                    recordings.append(
                        {"name": path.name, "size": path.stat().st_size, "transcribed": path.stem in profile.meetings()}
                    )
        meetings = []
        for stem in profile.meetings():
            record = load_meeting(profile.meeting_dir(stem))
            meetings.append(
                {
                    "stem": stem,
                    "source_name": record.source_name,
                    "duration": record.duration_seconds,
                    "created_at": record.created_at,
                    "has_minutes": (profile.meeting_dir(stem) / f"{stem}.minutes.md").exists(),
                }
            )
        return {
            "name": profile.name,
            "root": str(profile.root),
            "context": profile.context(),
            "glossary": glossary_path.read_text(encoding="utf-8") if glossary_path else '{\n  "rules": []\n}\n',
            "glossary_file": glossary_path.name if glossary_path else "glossary.json",
            "template": profile.template(),
            "template_is_default": not profile.template_path.exists(),
            "speakers": [{"name": n, "clips": len(c)} for n, c in library_people(profile.speakers_dir).items()],
            "recordings": recordings,
            "meetings": meetings,
        }

    def meeting_view(self, name: str, stem: str, refresh_clips: bool = False) -> dict[str, Any]:
        workspace = self.workspace(name)
        meeting = workspace.meeting_dir(stem)
        record = load_meeting(meeting)
        result = render_meeting(meeting, workspace.rules(), log=lambda _m: None)
        index = clips_dir(workspace.work_dir, stem) / CLIP_INDEX
        if refresh_clips or not index.exists():
            clips = extract_clips(record, workspace.work_dir, workspace.speakers_dir, rules=workspace.rules(), log=lambda _m: None)
        else:
            clips = [ClipInfo(**item) for item in json.loads(index.read_text(encoding="utf-8"))]
        map_path = meeting / SPEAKER_MAP_FILE
        minutes_path = meeting / f"{stem}.minutes.md"
        return {
            "stem": stem,
            "source_name": record.source_name,
            "duration": record.duration_seconds,
            "provider": record.provider,
            "model": record.model,
            "total_parts": record.total_parts,
            "reference_names": record.reference_names,
            "folded_labels": record.folded_labels,
            "collapsed_loops": record.collapsed_loops,
            "transcript": result.transcript_path.read_text(encoding="utf-8"),
            "repair_log": result.repair_log_path.read_text(encoding="utf-8"),
            "repairs": len(result.repairs),
            "speaker_map": load_speaker_map(map_path if map_path.exists() else None),
            "unmatched": sorted(result.unmatched_map_keys),
            "clips": [asdict(c) for c in clips],
            "library": list(library_people(workspace.speakers_dir)) if workspace.speakers_dir else [],
            "minutes": minutes_path.read_text(encoding="utf-8") if minutes_path.exists() else None,
        }

    # ------------------------------------------------------------ actions

    def create_profile(self, body: dict[str, Any]) -> dict[str, Any]:
        name = str(body.get("name", "")).strip()
        init_profile(name, self.profiles_dir)
        if body.get("template_default"):
            self.profile(name).template_path.write_text(default_template(), encoding="utf-8")
        return self.profile_view(name)

    def save_file(self, name: str, kind: str, text: str) -> dict[str, Any]:
        profile = self.profile(name)
        if kind == "context":
            profile.context_path.write_text(text, encoding="utf-8")
        elif kind == "template":
            profile.template_path.write_text(text, encoding="utf-8")
        elif kind == "glossary":
            path = profile.glossary_path or profile.root / "glossary.json"
            if path.suffix == ".json":
                try:
                    parse_glossary(json.loads(text))
                except ValueError as exc:
                    raise OpenMinutesError(f"Glossary is not valid JSON: {exc}") from exc
            path.write_text(text, encoding="utf-8")
        else:
            raise OpenMinutesError(f"Unknown profile file '{kind}'")
        return self.profile_view(name)

    def references(self, name: str, body: dict[str, Any]) -> SpeakerReferences:
        if body.get("no_references"):
            return SpeakerReferences()
        refs = [r for r in str(body.get("speaker_refs") or "").split(",") if r.strip()]
        return self.workspace(name).references(refs or None, log=lambda _m: None)

    def recording_path(self, name: str, filename: str) -> Path:
        path = _recordings_dir(self.profile(name)) / _safe_file(filename)
        if not path.exists():
            raise OpenMinutesError(f"Recording {filename} not found")
        return path

    def dry_run(self, name: str, body: dict[str, Any]) -> dict[str, Any]:
        path = self.recording_path(name, str(body.get("recording", "")))
        provider = str(body.get("provider") or "openai")
        references = self.references(name, body)
        row = dry_run(self.workspace(name), [path], provider, body.get("model") or None, DEFAULT_CHUNK_SECONDS, references)[0]
        return {
            "recording": path.name,
            "duration": row.duration_seconds,
            "size": row.size_bytes,
            "parts": row.parts,
            "cached_parts": row.cached_parts,
            "estimated_usd": round(row.estimated_usd, 4),
            "references": list(references.names),
        }

    def transcribe(self, name: str, body: dict[str, Any]) -> dict[str, Any]:
        path = self.recording_path(name, str(body.get("recording", "")))
        provider = str(body.get("provider") or "openai")
        api_key = body.get("api_key") or None
        references = self.references(name, body)
        workspace = self.workspace(name)

        def action(log: Callable[[str], None]) -> dict[str, Any]:
            record, _ = transcribe_and_render(
                workspace, probe_audio(path), provider, api_key, body.get("model") or None, references,
                chunk_seconds=DEFAULT_CHUNK_SECONDS, log=log,
            )
            log("extracting voice-id clips...")
            extract_clips(record, workspace.work_dir, workspace.speakers_dir, rules=workspace.rules(), log=log)
            return {"stem": record.stem}

        return {"job": self.jobs.start(action)}

    def save_speaker_map(self, name: str, stem: str, body: dict[str, Any]) -> dict[str, Any]:
        meeting = self.workspace(name).meeting_dir(stem)
        load_meeting(meeting)
        mapping = {str(k): str(v).strip() for k, v in (body.get("map") or {}).items() if str(v).strip()}
        (meeting / SPEAKER_MAP_FILE).write_text(json.dumps(mapping, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return self.meeting_view(name, stem)

    def promote(self, name: str, stem: str, body: dict[str, Any]) -> dict[str, Any]:
        workspace = self.workspace(name)
        clip = clips_dir(workspace.work_dir, stem) / _safe_file(str(body.get("file", "")))
        target = promote_clip(clip, str(body.get("name", "")), workspace.speakers_dir or self.profile(name).speakers_dir)
        return {"saved": str(target)}

    def minutes(self, name: str, stem: str, body: dict[str, Any]) -> dict[str, Any]:
        workspace = self.workspace(name)
        meeting = workspace.meeting_dir(stem)
        transcript = meeting / f"{stem}.transcript.txt"
        provider = str(body.get("provider") or "openai")
        model = body.get("model") or None
        api_key = body.get("api_key") or None
        resolve_api_key(provider, api_key)

        def action(log: Callable[[str], None]) -> dict[str, Any]:
            from open_minutes.docx_export import export_docx

            log(f"generating minutes with {provider} ({model or DEFAULT_MINUTES_MODELS[provider]})...")
            inputs = inputs_from_transcript(transcript, workspace.template(), workspace.context(), workspace.rules())
            markdown = generate_minutes(inputs, provider, api_key, model, log=log)
            path = meeting / f"{stem}.minutes.md"
            path.write_text(markdown, encoding="utf-8")
            export_docx(markdown, path.with_suffix(".docx"))
            log("done")
            return {"minutes": markdown}

        return {"job": self.jobs.start(action)}

    def save_minutes(self, name: str, stem: str, body: dict[str, Any]) -> dict[str, Any]:
        from open_minutes.docx_export import export_docx

        meeting = self.workspace(name).meeting_dir(stem)
        markdown = str(body.get("minutes", ""))
        path = meeting / f"{stem}.minutes.md"
        path.write_text(markdown, encoding="utf-8")
        export_docx(markdown, path.with_suffix(".docx"))
        return {"ok": True}

    def prompt(self, name: str, stem: str) -> str:
        workspace = self.workspace(name)
        transcript = workspace.meeting_dir(stem) / f"{stem}.transcript.txt"
        inputs = inputs_from_transcript(transcript, workspace.template(), workspace.context(), workspace.rules())
        return f"<system>\n{system_prompt()}\n</system>\n\n<user>\n{build_user_prompt(inputs)}</user>\n"

    def download(self, name: str, stem: str, kind: str) -> tuple[Path, str]:
        meeting = self.workspace(name).meeting_dir(stem)
        files = {
            "transcript": f"{stem}.transcript.txt",
            "repair-log": f"{stem}.repair-log.txt",
            "minutes-md": f"{stem}.minutes.md",
            "minutes-docx": f"{stem}.minutes.docx",
            "speaker-map": SPEAKER_MAP_FILE,
        }
        if kind not in files:
            raise OpenMinutesError(f"Unknown download '{kind}'")
        path = meeting / files[kind]
        if kind == "minutes-docx" and not path.exists() and (meeting / files["minutes-md"]).exists():
            from open_minutes.docx_export import export_docx

            export_docx((meeting / files["minutes-md"]).read_text(encoding="utf-8"), path)
        if not path.exists():
            raise OpenMinutesError(f"{files[kind]} has not been created yet")
        return path, files[kind]


def _static(name: str) -> bytes:
    return resources.files("open_minutes.resources").joinpath("ui", name).read_bytes()


def make_handler(app: App, port: int) -> type[BaseHTTPRequestHandler]:
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = f"open-minutes/{__version__}"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        # ---------------------------------------------------- plumbing

        def _send(self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: Any, status: int = 200) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _error(self, message: str, status: int = 400) -> None:
            self._json({"error": message}, status)

        def _body_bytes(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_UPLOAD_BYTES:
                raise OpenMinutesError("Upload too large")
            return self.rfile.read(length) if length else b""

        def _body_json(self) -> dict[str, Any]:
            raw = self._body_bytes()
            return json.loads(raw.decode("utf-8")) if raw else {}

        def _guard(self, mutating: bool) -> bool:
            # Reject DNS-rebinding requests (foreign Host) and cross-site writes (a custom
            # header cannot be set by a plain cross-origin form or image request).
            if self.headers.get("Host", "") not in allowed_hosts:
                self._error("Forbidden host", HTTPStatus.FORBIDDEN)
                return False
            if mutating and self.headers.get(CSRF_HEADER) != "1":
                self._error("Missing request header", HTTPStatus.FORBIDDEN)
                return False
            return True

        def _route(self, method: str) -> None:
            path = urlparse(self.path).path
            parts = [unquote(p) for p in path.strip("/").split("/") if p]
            try:
                if not self._guard(method != "GET"):
                    return
                if method == "GET" and (not parts or parts == ["index.html"]):
                    self._send(200, _static("index.html"), "text/html; charset=utf-8")
                    return
                if method == "GET" and len(parts) == 1 and parts[0] in ("app.js", "app.css"):
                    kind = "text/javascript" if parts[0].endswith(".js") else "text/css"
                    self._send(200, _static(parts[0]), f"{kind}; charset=utf-8")
                    return
                if not parts or parts[0] != "api":
                    self._error("Not found", 404)
                    return
                self._api(method, parts[1:])
            except OpenMinutesError as exc:
                self._error(str(exc))
            except (ValueError, KeyError) as exc:
                self._error(f"Bad request: {exc}")
            except Exception as exc:
                traceback.print_exc()
                self._error(f"{type(exc).__name__}: {exc}", 500)

        def _api(self, method: str, p: list[str]) -> None:
            if method == "GET" and p == ["status"]:
                return self._json(app.status())
            if p == ["profiles"]:
                if method == "GET":
                    return self._json(list_profiles(app.profiles_dir))
                if method == "POST":
                    return self._json(app.create_profile(self._body_json()))
            if method == "GET" and len(p) == 2 and p[0] == "jobs":
                job = app.jobs.get(p[1])
                return self._json(job) if job else self._error("No such job", 404)
            if len(p) >= 2 and p[0] == "profiles":
                name = p[1]
                rest = p[2:]
                if method == "GET" and not rest:
                    return self._json(app.profile_view(name))
                if method == "PUT" and len(rest) == 2 and rest[0] == "files":
                    return self._json(app.save_file(name, rest[1], self._body_bytes().decode("utf-8")))
                if method == "PUT" and len(rest) == 2 and rest[0] == "recordings":
                    filename = _safe_file(rest[1])
                    if Path(filename).suffix.lower() not in AUDIO_SUFFIXES:
                        raise OpenMinutesError(f"{filename} is not a supported audio file")
                    folder = _recordings_dir(app.profile(name))
                    folder.mkdir(parents=True, exist_ok=True)
                    remaining = int(self.headers.get("Content-Length") or 0)
                    if remaining > MAX_UPLOAD_BYTES:
                        raise OpenMinutesError("Upload too large")
                    partial = folder / f".{filename}.uploading"
                    with partial.open("wb") as handle:
                        while remaining > 0:
                            block = self.rfile.read(min(remaining, 1 << 20))
                            if not block:
                                break
                            handle.write(block)
                            remaining -= len(block)
                    partial.replace(folder / filename)
                    return self._json(app.profile_view(name))
                if method == "POST" and rest == ["dry-run"]:
                    return self._json(app.dry_run(name, self._body_json()))
                if method == "POST" and rest == ["transcribe"]:
                    return self._json(app.transcribe(name, self._body_json()))
                if len(rest) >= 2 and rest[0] == "meetings":
                    stem = _safe_file(rest[1])
                    tail = rest[2:]
                    if method == "GET" and not tail:
                        return self._json(app.meeting_view(name, stem))
                    if method == "POST" and tail == ["clips"]:
                        return self._json(app.meeting_view(name, stem, refresh_clips=True))
                    if method == "GET" and len(tail) == 2 and tail[0] == "clips":
                        clip = clips_dir(app.workspace(name).work_dir, stem) / _safe_file(tail[1])
                        if not clip.exists():
                            return self._error("No such clip", 404)
                        return self._send(200, clip.read_bytes(), "audio/wav")
                    if method == "PUT" and tail == ["speaker-map"]:
                        return self._json(app.save_speaker_map(name, stem, self._body_json()))
                    if method == "POST" and tail == ["promote"]:
                        return self._json(app.promote(name, stem, self._body_json()))
                    if method == "POST" and tail == ["minutes"]:
                        return self._json(app.minutes(name, stem, self._body_json()))
                    if method == "PUT" and tail == ["minutes"]:
                        return self._json(app.save_minutes(name, stem, self._body_json()))
                    if method == "GET" and tail == ["prompt"]:
                        return self._send(200, app.prompt(name, stem).encode("utf-8"), "text/plain; charset=utf-8")
                    if method == "GET" and len(tail) == 2 and tail[0] == "download":
                        path, filename = app.download(name, stem, tail[1])
                        kind = mimetypes.guess_type(filename)[0] or "application/octet-stream"
                        return self._send(
                            200, path.read_bytes(), kind,
                            {"Content-Disposition": f'attachment; filename="{filename}"'},
                        )
            return self._error("Not found", 404)

        def do_GET(self) -> None:  # noqa: N802
            self._route("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._route("POST")

        def do_PUT(self) -> None:  # noqa: N802
            self._route("PUT")

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, profiles_dir: Path | None = None, open_browser: bool = True) -> None:
    app = App(profiles_dir)
    server = ThreadingHTTPServer((host, port), make_handler(app, port))
    url = f"http://localhost:{port}/"
    print(f"open-minutes UI running at {url}  (profiles: {app.profiles_dir})")
    print("Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
