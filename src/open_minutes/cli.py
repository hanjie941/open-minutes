"""``open-minutes`` command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from open_minutes import __version__
from open_minutes.audio import DEFAULT_CHUNK_SECONDS, collect_inputs, format_size, probe_audio
from open_minutes.errors import OpenMinutesError
from open_minutes.providers import DEFAULT_MINUTES_MODELS
from open_minutes.references import MAX_SPEAKER_REFERENCES, SpeakerReferences
from open_minutes.segments import format_timestamp
from open_minutes.workspace import Workspace, dry_run, make_workspace, transcribe_and_render


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(Path("~/.open-minutes/.env").expanduser())
    load_dotenv(override=True)


def _profile_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--profile", "-p", help="Named profile (context, glossary, speakers, template).")
    parser.add_argument(
        "--profiles-dir", type=Path, default=None,
        help="Where profiles live (default: $OPEN_MINUTES_PROFILES_DIR, ./profiles, or ~/.open-minutes/profiles).",
    )


def _workspace_args(parser: argparse.ArgumentParser) -> None:
    _profile_args(parser)
    parser.add_argument("--output-dir", type=Path, default=None, help="Meetings folder (default: profile's meetings/ or ./minutes-output).")
    parser.add_argument("--work-dir", type=Path, default=None, help="Cache folder (default: profile's .cache/ or ./.work).")
    parser.add_argument("--glossary", type=Path, default=None, help="Glossary .json/.yaml overriding the profile's.")


def _workspace(args: argparse.Namespace) -> Workspace:
    return make_workspace(
        profile=getattr(args, "profile", None),
        profiles_dir=getattr(args, "profiles_dir", None),
        output_dir=getattr(args, "output_dir", None),
        work_dir=getattr(args, "work_dir", None),
        speakers_dir=getattr(args, "speakers_dir", None),
        glossary=getattr(args, "glossary", None),
        template=getattr(args, "template", None),
        context=getattr(args, "context", None),
    )


def _meeting_dir(workspace: Workspace, target: str) -> Path:
    """Accept a meeting folder, a file inside one, a recording path, or a bare stem."""
    path = Path(target)
    if path.is_dir() and (path / "meeting.json").exists():
        return path
    if path.is_file() and (path.parent / "meeting.json").exists():
        return path.parent
    stem = path.name.split(".transcript")[0] if ".transcript" in path.name else path.stem if path.suffix else path.name
    return workspace.meeting_dir(stem)


def _transcript_path(workspace: Workspace, target: str) -> Path:
    path = Path(target)
    if path.is_file():
        return path
    meeting = _meeting_dir(workspace, target)
    candidate = meeting / f"{meeting.name}.transcript.txt"
    if candidate.exists():
        return candidate
    raise OpenMinutesError(f"No transcript found for '{target}' (looked for {candidate})")


# ---------------------------------------------------------------- profile


def cmd_profile(args: argparse.Namespace) -> int:
    from open_minutes.profiles import init_profile, list_profiles, load_profile, resolve_profiles_dir

    if args.profile_command == "init":
        profile = init_profile(args.name, args.profiles_dir, args.copy_from)
        print(f"Created profile '{profile.name}' at {profile.root}")
        print("Edit context.md and glossary.json, drop 2-10 s voice clips into speakers/, optionally add template.md.")
    elif args.profile_command == "list":
        base = resolve_profiles_dir(args.profiles_dir)
        names = list_profiles(args.profiles_dir)
        print(f"Profiles in {base}:")
        for name in names:
            print(f"  {name}")
        if not names:
            print("  (none) - create one with: open-minutes profile init <name>")
    elif args.profile_command == "show":
        profile = load_profile(args.name, args.profiles_dir)
        from open_minutes.embeddings import library_people

        print(f"Profile   : {profile.name}")
        print(f"Folder    : {profile.root}")
        print(f"Context   : {'yes' if profile.context_path.exists() else 'no'}")
        print(f"Glossary  : {profile.glossary_path.name if profile.glossary_path else 'no'}")
        print(f"Template  : {'custom' if profile.template_path.exists() else 'built-in default'}")
        people = library_people(profile.speakers_dir)
        print(f"Speakers  : {', '.join(f'{n} ({len(c)} clip(s))' for n, c in people.items()) or 'none'}")
        print(f"Meetings  : {', '.join(profile.meetings()) or 'none'}")
    return 0


# ---------------------------------------------------------------- transcribe


def cmd_transcribe(args: argparse.Namespace) -> int:
    workspace = _workspace(args)
    inputs = collect_inputs(args.input)
    if not inputs:
        raise OpenMinutesError(f"No audio files found in {args.input}")
    chunk_seconds = args.chunk_minutes * 60
    print(f"Found {len(inputs)} recording(s) in {args.input}\n")

    # Resolve the cast before the dry-run exit, so an unusable set of references is
    # reported while nothing has been spent rather than after the first upload.
    references = (
        SpeakerReferences()
        if args.no_references
        else workspace.references(args.speaker_refs.split(",") if args.speaker_refs else None)
    )
    if args.speaker_map is not None:
        from open_minutes.segments import load_speaker_map

        mapping = load_speaker_map(args.speaker_map)
        print(f"    speaker map {args.speaker_map}: {len(mapping)} name(s) look valid")

    rows = dry_run(workspace, inputs, args.provider, args.model, chunk_seconds, references)
    for row in rows:
        cached = f", {row.cached_parts} cached" if row.cached_parts else ""
        print(
            f"  {row.path.name}: {format_timestamp(row.duration_seconds)} "
            f"({format_size(row.size_bytes)}, {row.parts} request(s){cached}) -> ${row.estimated_usd:.2f}"
        )
    total_minutes = sum(r.duration_seconds for r in rows) / 60
    total_cost = sum(r.estimated_usd for r in rows)
    print(f"\nTotal: {total_minutes:.1f} minutes -> estimated ${total_cost:.2f} with {args.provider}\n")

    if args.dry_run:
        print("Dry run: no API calls made.")
        return 0

    failures = 0
    for index, path in enumerate(inputs, start=1):
        print(f"[{index}/{len(inputs)}] {path.name}")
        try:
            record, result = transcribe_and_render(
                workspace, probe_audio(path), args.provider, args.api_key, args.model, references,
                chunk_seconds=chunk_seconds, parts=args.parts, concurrency=args.concurrency,
                ignore_cache=args.ignore_cache, keep_json=args.keep_json,
                speaker_map=args.speaker_map, repair=not args.no_repair,
            )
            print(f"    {len(result.segments)} segments -> {result.transcript_path}")
            if result.repairs:
                print(f"    repair log -> {result.repair_log_path}")
        except OpenMinutesError as exc:
            failures += 1
            print(f"    FAILED: {exc}", file=sys.stderr)
        print()
    if failures:
        print(f"Completed with {failures} failure(s).", file=sys.stderr)
        return 1
    print("All recordings transcribed. Next: open-minutes extract-clips <stem> to name speakers.")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    from open_minutes.engine import render_meeting

    workspace = _workspace(args)
    meeting = _meeting_dir(workspace, args.meeting)
    result = render_meeting(meeting, [] if args.no_repair else workspace.rules(), args.speaker_map)
    print(f"Re-rendered from cache (no charge): {result.transcript_path}")
    print(f"Repair log: {result.repair_log_path}")
    return 0


def cmd_extract_clips(args: argparse.Namespace) -> int:
    from open_minutes.clips import clips_dir, extract_clips, suggested_map
    from open_minutes.engine import load_meeting

    workspace = _workspace(args)
    meeting = _meeting_dir(workspace, args.meeting)
    record = load_meeting(meeting)
    log = (lambda message: print(message, file=sys.stderr)) if args.json else print
    clips = extract_clips(
        record, workspace.work_dir, workspace.speakers_dir,
        suggest=not args.no_suggest, force=args.force, rules=workspace.rules(), log=log,
    )
    folder = clips_dir(workspace.work_dir, record.stem)
    suggestions = suggested_map(clips)
    if suggestions:
        (meeting / "speaker-map.suggested.json").write_text(json.dumps(suggestions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(
            {
                "meeting": str(meeting),
                "clips_dir": str(folder),
                "speaker_map": str(meeting / "speaker-map.json"),
                "clips": [{**c.__dict__, "path": str(folder / c.file)} for c in clips],
            },
            indent=2, ensure_ascii=False,
        ))
        return 0
    if not clips:
        print("Every speaker is already named by a voice reference.")
        return 0
    print(f"Voice-id clips in {folder}:\n")
    for clip in clips:
        hint = ""
        if clip.suggestion:
            hint = f"  suggestion: {clip.suggestion} ({clip.suggestion_score:.2f}{', confident' if clip.suggestion_confident else ', low confidence'})"
        print(f"  {clip.file:<14} {clip.label:<14} [{format_timestamp(clip.start)} - {format_timestamp(clip.end)}] talk {clip.talk_seconds:.0f}s{hint}")
        print(f"      \"{clip.quote}\"")
    print(f"\nListen, then write {meeting / 'speaker-map.json'} such as")
    print('  {"' + clips[0].label + '": "Full Name"}')
    print("and run: open-minutes render " + record.stem + (f" --profile {args.profile}" if args.profile else ""))
    if suggestions:
        print(f"Confident suggestions were written to {meeting / 'speaker-map.suggested.json'} for you to confirm.")
    return 0


def cmd_speakers_add(args: argparse.Namespace) -> int:
    from open_minutes.clips import promote_clip

    workspace = _workspace(args)
    if workspace.speakers_dir is None:
        raise OpenMinutesError("Pass --profile or --speakers-dir to choose the speaker library.")
    target = promote_clip(args.clip, args.name, workspace.speakers_dir)
    print(f"Added {args.clip.name} to the speaker library as {target}")
    return 0


def cmd_repair(args: argparse.Namespace) -> int:
    from open_minutes.glossary import render_repair_log, repair_lines, repair_segments
    from open_minutes.render import parse_transcript, render_segments

    workspace = _workspace(args)
    rules = workspace.rules()
    if not rules:
        raise OpenMinutesError("No glossary rules found. Pass --glossary or a --profile with glossary.json.")
    text = args.file.read_text(encoding="utf-8")
    segments = parse_transcript(text)
    if segments:
        repaired_segments, entries = repair_segments(segments, rules)
        header_end = text.find(render_segments(segments[:1]).splitlines()[0])
        repaired = text[:header_end] + render_segments(repaired_segments)
    else:
        repaired, entries = repair_lines(text, rules)
    output = args.output or args.file.with_name(args.file.stem + ".repaired" + args.file.suffix)
    output.write_text(repaired, encoding="utf-8")
    log_text = render_repair_log(entries, args.file.name)
    log_path = args.log or output.with_name(args.file.stem + ".repair-log.txt")
    log_path.write_text(log_text, encoding="utf-8")
    print(log_text)
    print(f"Repaired text -> {output}\nRepair log    -> {log_path}")
    return 0


def _minutes_inputs(args: argparse.Namespace):  # type: ignore[no-untyped-def]
    from open_minutes.minutes import inputs_from_transcript

    workspace = _workspace(args)
    transcript = _transcript_path(workspace, args.transcript)
    return workspace, transcript, inputs_from_transcript(transcript, workspace.template(), workspace.context(), workspace.rules())


def cmd_prompt(args: argparse.Namespace) -> int:
    from open_minutes.minutes import build_user_prompt, system_prompt

    _, transcript, inputs = _minutes_inputs(args)
    text = f"<system>\n{system_prompt()}\n</system>\n\n<user>\n{build_user_prompt(inputs)}</user>\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Prompt for {transcript.name} -> {args.output}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_minutes(args: argparse.Namespace) -> int:
    from open_minutes.docx_export import export_docx
    from open_minutes.minutes import generate_minutes

    _, transcript, inputs = _minutes_inputs(args)
    model = args.model or DEFAULT_MINUTES_MODELS[args.provider]
    print(f"Generating minutes for {transcript.name} with {args.provider} ({model})...")
    markdown = generate_minutes(inputs, args.provider, args.api_key, model)
    stem = transcript.name.split(".transcript")[0]
    output = args.output or transcript.with_name(f"{stem}.minutes.md")
    output.write_text(markdown, encoding="utf-8")
    print(f"Minutes -> {output}")
    if not args.no_docx:
        print(f"Word    -> {export_docx(markdown, output.with_suffix('.docx'))}")
    return 0


def cmd_export_docx(args: argparse.Namespace) -> int:
    from open_minutes.docx_export import export_docx

    output = args.output or args.markdown.with_suffix(".docx")
    export_docx(args.markdown.read_text(encoding="utf-8"), output)
    print(f"Word -> {output}")
    return 0


def cmd_inbox(args: argparse.Namespace) -> int:
    from open_minutes.clips import extract_clips
    from open_minutes.inbox import InboxState, run_inbox

    workspace = _workspace(args)
    if workspace.profile is None:
        raise OpenMinutesError("inbox needs --profile so results and state have a home.")
    chunk_seconds = args.chunk_minutes * 60
    references = workspace.references(args.speaker_refs.split(",") if args.speaker_refs else None)

    def estimate(path: Path) -> tuple[int, float]:
        row = dry_run(workspace, [path], args.provider, args.model, chunk_seconds, references)[0]
        return row.parts, row.estimated_usd

    def process(path: Path) -> None:
        record, result = transcribe_and_render(
            workspace, probe_audio(path), args.provider, args.api_key, args.model, references,
            chunk_seconds=chunk_seconds,
        )
        print(f"    transcript -> {result.transcript_path}")
        clips = extract_clips(record, workspace.work_dir, workspace.speakers_dir, rules=workspace.rules())
        if clips:
            print(f"    {len(clips)} speaker(s) to name: open-minutes extract-clips {record.stem} --profile {args.profile}")

    print(f"Inbox {args.folder} -> profile '{args.profile}' ({'watching' if args.watch else 'single scan'})")
    processed = run_inbox(
        args.folder, InboxState(workspace.profile.inbox_state_path), estimate, process,
        watch=args.watch, interval=args.interval, approve=args.approve or (),
    )
    print(f"Processed {processed} recording(s).")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Set up the demo profile and render the bundled sample response, with no API key."""
    import shutil

    from open_minutes.cache import response_cache_path
    from open_minutes.clips import extract_clips
    from open_minutes.profiles import init_profile, list_profiles

    example = args.example_dir
    audio = example / "demo-meeting.m4a"
    sample = example / "sample" / "demo-meeting.diarized.json"
    if not audio.exists() or not sample.exists():
        raise OpenMinutesError(f"Demo files not found in {example}. Run from the repository root or pass --example-dir.")
    if args.name not in list_profiles(args.profiles_dir):
        init_profile(args.name, args.profiles_dir, copy_from=example)
        print(f"Created profile '{args.name}' from {example}")
    workspace = make_workspace(profile=args.name, profiles_dir=args.profiles_dir)

    cache = response_cache_path(workspace.work_dir, audio.stem, 1)
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sample, cache)
        print("Seeded the cache with the pre-baked sample response (so this run costs nothing).")

    record, result = transcribe_and_render(
        workspace, probe_audio(audio), "openai", None, None, SpeakerReferences(), chunk_seconds=DEFAULT_CHUNK_SECONDS,
    )
    print(f"\nTranscript : {result.transcript_path}\nRepair log : {result.repair_log_path}\n")
    clips = extract_clips(record, workspace.work_dir, workspace.speakers_dir, rules=workspace.rules())
    for clip in clips:
        suggestion = f"  (suggested: {clip.suggestion})" if clip.suggestion else ""
        print(f"  {clip.label}: {clip.file} [{format_timestamp(clip.start)}] \"{clip.quote[:70]}...\"{suggestion}")
    profile_flag = f"--profile {args.name}" + (f" --profiles-dir {args.profiles_dir}" if args.profiles_dir else "")
    print(
        "\nNext steps:\n"
        f"  1. Listen to the clips above, then save {workspace.meeting_dir(record.stem) / 'speaker-map.json'}\n"
        '     e.g. {"A": "Maya", "B": "Daniel", "C": "Priya"}\n'
        f"  2. open-minutes render {record.stem} {profile_flag}\n"
        f"  3. open-minutes minutes {record.stem} {profile_flag} --provider openai|anthropic|gemini\n"
        f"     (or, inside Cursor / Claude Code / Codex: open-minutes prompt {record.stem} {profile_flag})"
    )
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    from open_minutes.server import serve

    serve(host=args.host, port=args.port, profiles_dir=args.profiles_dir, open_browser=not args.no_browser)
    return 0


# ---------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="open-minutes",
        description="BYOK meeting transcription and minutes: OpenAI / Anthropic / Gemini, your keys, your data.",
    )
    parser.add_argument("--version", action="version", version=f"open-minutes {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    profile = sub.add_parser("profile", help="Create, list and inspect profiles.")
    profile_sub = profile.add_subparsers(dest="profile_command", required=True)
    p_init = profile_sub.add_parser("init", help="Create a profile.")
    p_init.add_argument("name")
    p_init.add_argument("--from", dest="copy_from", type=Path, default=None, help="Copy an existing profile folder, e.g. examples/demo.")
    p_list = profile_sub.add_parser("list", help="List profiles.")
    p_show = profile_sub.add_parser("show", help="Show a profile's contents.")
    p_show.add_argument("name")
    for p in (p_init, p_list, p_show):
        p.add_argument("--profiles-dir", type=Path, default=None)
    profile.set_defaults(func=cmd_profile)

    t = sub.add_parser("transcribe", help="Transcribe recordings with speaker labels (cached, resumable).")
    t.add_argument("input", type=Path, help="Audio file, or folder of audio files.")
    _workspace_args(t)
    t.add_argument("--provider", choices=("openai", "gemini"), default="openai")
    t.add_argument("--model", default=None, help="Override the transcription model.")
    t.add_argument("--api-key", default=None, help="API key (prefer OPENAI_API_KEY / GEMINI_API_KEY env vars).")
    t.add_argument("--speakers-dir", type=Path, default=None, help="Voice clip library (default: profile's speakers/).")
    t.add_argument("--speaker-refs", default=None, help=f"Comma-separated names from the library to send (max {MAX_SPEAKER_REFERENCES}).")
    t.add_argument("--no-references", action="store_true", help="Send no voice references (fully anonymous labels).")
    t.add_argument("--speaker-map", type=Path, default=None, help='JSON {"A (part 2)": "Name"} applied at render time.')
    t.add_argument("--chunk-minutes", type=float, default=DEFAULT_CHUNK_SECONDS / 60, help="Max minutes per request (default 20; the API rejects ~25).")
    t.add_argument("--concurrency", type=int, default=10, help="Parts transcribed at once (default 10).")
    t.add_argument("--parts", default="all", help="Which parts to send, e.g. '1', '1,3', '2-4' (default all).")
    t.add_argument("--dry-run", action="store_true", help="Report durations, parts and estimated cost; call no API.")
    t.add_argument("--keep-json", action="store_true", help="Also write the raw diarized JSON responses.")
    t.add_argument("--ignore-cache", action="store_true", help="Re-transcribe even when cached (costs money again).")
    t.add_argument("--no-repair", action="store_true", help="Skip glossary repair.")
    t.set_defaults(func=cmd_transcribe)

    r = sub.add_parser("render", help="Re-render a transcript from cache with a new speaker map or glossary (free).")
    r.add_argument("meeting", help="Meeting stem, meeting folder, or transcript path.")
    _workspace_args(r)
    r.add_argument("--speaker-map", type=Path, default=None)
    r.add_argument("--no-repair", action="store_true")
    r.set_defaults(func=cmd_render)

    c = sub.add_parser("extract-clips", help="Cut a 6-8 s voice-id clip per unnamed speaker.")
    c.add_argument("meeting", help="Meeting stem, meeting folder, or transcript path.")
    _workspace_args(c)
    c.add_argument("--speakers-dir", type=Path, default=None)
    c.add_argument("--no-suggest", action="store_true", help="Skip local embedding suggestions.")
    c.add_argument("--force", action="store_true", help="Re-cut clips even if they exist.")
    c.add_argument("--json", action="store_true", help="Machine-readable output (for AI agents).")
    c.set_defaults(func=cmd_extract_clips)

    s = sub.add_parser("speakers", help="Manage the profile's speaker library.")
    s_sub = s.add_subparsers(dest="speakers_command", required=True)
    s_add = s_sub.add_parser("add", help="Promote a verified clip into speakers/.")
    s_add.add_argument("clip", type=Path)
    s_add.add_argument("--name", required=True)
    _profile_args(s_add)
    s_add.add_argument("--speakers-dir", type=Path, default=None)
    s_add.set_defaults(func=cmd_speakers_add)

    rp = sub.add_parser("repair", help="Apply glossary rules to a transcript and write a diff log.")
    rp.add_argument("file", type=Path)
    _profile_args(rp)
    rp.add_argument("--glossary", type=Path, default=None)
    rp.add_argument("--output", "-o", type=Path, default=None)
    rp.add_argument("--log", type=Path, default=None)
    rp.set_defaults(func=cmd_repair)

    for name, func, help_text in (
        ("minutes", cmd_minutes, "Generate minutes with OpenAI, Anthropic or Gemini (BYOK)."),
        ("prompt", cmd_prompt, "Print the full minutes prompt for an AI IDE agent (no API call)."),
    ):
        m = sub.add_parser(name, help=help_text)
        m.add_argument("transcript", help="Transcript path or meeting stem.")
        _workspace_args(m)
        m.add_argument("--template", type=Path, default=None)
        m.add_argument("--context", type=Path, default=None)
        m.add_argument("--output", "-o", type=Path, default=None)
        if name == "minutes":
            m.add_argument("--provider", choices=tuple(DEFAULT_MINUTES_MODELS), default="openai")
            m.add_argument("--model", default=None, help=f"Defaults: {DEFAULT_MINUTES_MODELS}")
            m.add_argument("--api-key", default=None)
            m.add_argument("--no-docx", action="store_true")
        m.set_defaults(func=func)

    d = sub.add_parser("export-docx", help="Convert minutes Markdown to a styled .docx.")
    d.add_argument("markdown", type=Path)
    d.add_argument("--output", "-o", type=Path, default=None)
    d.set_defaults(func=cmd_export_docx)

    i = sub.add_parser("inbox", help="Scan or watch a synced folder; dry-run new recordings and wait for approval.")
    i.add_argument("folder", type=Path)
    _profile_args(i)
    i.add_argument("--watch", action="store_true", help="Keep watching instead of scanning once.")
    i.add_argument("--interval", type=float, default=30.0, help="Seconds between scans when watching.")
    i.add_argument("--approve", action="append", help="Approve a recording by file name (repeatable).")
    i.add_argument("--provider", choices=("openai", "gemini"), default="openai")
    i.add_argument("--model", default=None)
    i.add_argument("--api-key", default=None)
    i.add_argument("--speaker-refs", default=None)
    i.add_argument("--chunk-minutes", type=float, default=DEFAULT_CHUNK_SECONDS / 60)
    i.set_defaults(func=cmd_inbox)

    demo = sub.add_parser("demo", help="Try the pipeline on the bundled demo meeting with no API key.")
    demo.add_argument("--example-dir", type=Path, default=Path("examples/demo"))
    demo.add_argument("--name", default="demo", help="Profile name to create (default: demo).")
    demo.add_argument("--profiles-dir", type=Path, default=None)
    demo.set_defaults(func=cmd_demo)

    for name in ("ui", "serve"):
        u = sub.add_parser(name, help="Start the local browser UI on localhost.")
        u.add_argument("--host", default="127.0.0.1")
        u.add_argument("--port", type=int, default=8765)
        u.add_argument("--profiles-dir", type=Path, default=None)
        u.add_argument("--no-browser", action="store_true")
        u.set_defaults(func=cmd_ui)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _load_env()
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except OpenMinutesError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
