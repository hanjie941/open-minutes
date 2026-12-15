# open-minutes

[![CI](https://github.com/hanjie941/open-minutes/actions/workflows/ci.yml/badge.svg)](https://github.com/hanjie941/open-minutes/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

**Open-source meeting minutes, bring your own key.** Turn a recording into a speaker-labelled
transcript, name the speakers by ear, repair misheard terminology with an auditable diff log,
and generate structured minutes with OpenAI, Anthropic or Gemini. Export them as Markdown or a
styled Word document.

Your keys and recordings go only to the provider you choose. There is no open-minutes account
and no backend that stores either.

<p align="center"><img src="docs/images/web-demo-minutes.png" alt="Minutes view in the hosted demo" width="760"></p>

## Pick a workflow

| | Best for | You need |
|---|---|---|
| **[Hosted web app](#hosted-web-app)**: [minutes.mrjacklee.com](https://minutes.mrjacklee.com) | Trying it in 30 seconds, occasional use | A browser (plus a key to run live) |
| **[Local UI](#local-ui) and [command line](#command-line)** | Long recordings, recurring meetings, named profiles, caching | Python 3.11+, ffmpeg, a key |
| **[Agent workflows](#agent-workflows)**: Cursor, Claude Code, Codex | Writing minutes with your IDE's model at no extra LLM cost | The CLI and an AI IDE |

## Hosted web app

Open **[minutes.mrjacklee.com](https://minutes.mrjacklee.com)**.

- **Demo, no key needed.** A bundled one-minute fictional meeting runs through the real engine.
  You can play each unnamed speaker's clip beside their quote and name them, edit the glossary
  and watch the diff log update live, read the minutes, and download Markdown or `.docx`.
- **Use your own key.** Upload a recording. The app shows the duration and estimated cost before
  spending anything, then transcribes with OpenAI `gpt-4o-transcribe-diarize` or Gemini and
  writes minutes with OpenAI, Anthropic or Gemini.

Everything runs in your browser. Audio is decoded and chunked with Web Audio, requests go
directly from the browser to the provider, and keys live in memory, or in this tab's
`sessionStorage` if you opt in. The app has no API routes. See
[`web/README.md`](web/README.md) for development and Vercel deployment.

## Command line

### Install

```bash
pip install "git+https://github.com/hanjie941/open-minutes"   # or: git clone ... && pip install -e .
```

You also need **ffmpeg** on your `PATH`: `brew install ffmpeg` on macOS,
`winget install Gyan.FFmpeg` on Windows, `sudo apt install ffmpeg` on Debian/Ubuntu.

Put your keys in a `.env` file (see [`.env.example`](.env.example)) or export them:
`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

### Two-minute demo (no key needed)

From a clone of this repository:

```bash
open-minutes demo                       # creates the "demo" profile, renders the bundled sample
open-minutes extract-clips demo-meeting --profile demo
echo '{"A": "Maya", "B": "Daniel", "C": "Priya"}' > ~/.open-minutes/profiles/demo/meetings/demo-meeting/speaker-map.json
open-minutes render demo-meeting --profile demo     # free re-render with names
open-minutes prompt demo-meeting --profile demo     # the exact minutes prompt
```

With an OpenAI key, run the real thing on the demo audio:

```bash
open-minutes transcribe examples/demo/demo-meeting.m4a --profile demo --dry-run   # ~$0.01, nothing spent
open-minutes transcribe examples/demo/demo-meeting.m4a --profile demo
open-minutes minutes demo-meeting --profile demo --provider anthropic             # or openai / gemini
```

### Everyday use

```bash
open-minutes profile init my-team                  # ~/.open-minutes/profiles/my-team/
open-minutes transcribe call.m4a -p my-team --dry-run
open-minutes transcribe call.m4a -p my-team        # cached per part; re-runs are free
open-minutes extract-clips call -p my-team         # one 6-8 s clip per unnamed speaker
#   ...listen, then write meetings/call/speaker-map.json
open-minutes render call -p my-team                # apply names + glossary, no API call
open-minutes minutes call -p my-team --provider openai   # writes call.minutes.md and .docx
```

| Command | What it does |
|---|---|
| `profile init / list / show` | Manage named profiles (`--from examples/demo` copies one) |
| `transcribe <file-or-folder>` | Diarized transcription with OpenAI (default) or `--provider gemini`. Flags: `--dry-run`, `--parts 2-3`, `--speaker-refs "A,B"`, `--speaker-map`, `--keep-json`, `--ignore-cache`, `--chunk-minutes`, `--concurrency` |
| `render <meeting>` | Re-render from cache with a new speaker map or glossary at no cost |
| `extract-clips <meeting>` | Voice-id clips plus quotes; `--json` for agents; local voice-match suggestions if the extra is installed |
| `speakers add <clip> --name X` | Promote a verified clip into the profile's speaker library |
| `repair <file>` | Apply a glossary to any transcript or text file and write a diff log |
| `minutes <meeting>` | BYOK minutes with `--provider openai\|anthropic\|gemini` and optional `--model` |
| `prompt <meeting>` | Print the full minutes prompt (for AI IDEs) |
| `export-docx <minutes.md>` | Styled Word export |
| `inbox <folder> -p X [--watch]` | Watch a synced folder (OneDrive, Google Drive, Dropbox) for new recordings; dry-run each and wait for approval |
| `ui` / `serve` | Local browser UI |

### Watch a phone-recordings folder

```bash
open-minutes inbox "~/OneDrive/Recordings" --profile my-team --watch
# [inbox] standup.m4a: 00:23:41, 21.7 MB, 2 part(s), estimated $0.14
#         Transcribe now? [y]es / [N]o / [s]kip forever:
```

Files still being synced are ignored until they stop changing. Nothing is sent to an API without
a "yes", or without `--approve <file>` when you run it non-interactively.

### Optional: local speaker matching on CPU

```bash
pip install "open-minutes[embeddings]"
```

`extract-clips` then compares each unnamed clip with every clip in the profile's `speakers/`
library, using SpeechBrain ECAPA on your CPU, and pre-fills a suggested speaker map for you to
confirm. This works around the API's limit of four voice references and keeps names consistent
across parts. Without the extra, everything else works and you get a one-line install hint.

## Local UI

For anyone without an AI IDE subscription:

```bash
open-minutes ui        # http://localhost:8765
```

You can manage profiles (context, glossary, template, speaker library) and upload a recording.
The UI shows the duration, parts and estimated cost before transcribing with your key. You can
play each unnamed `p<part>-<label>.wav` clip next to its quote, type names (with voice-match
suggestions when the embeddings extra is installed), add verified clips to the speaker library,
and re-render for free. You can then generate minutes with OpenAI, Anthropic or Gemini, or copy
the prompt into an AI IDE, and download Markdown, `.docx`, the transcript and the repair log.

The server uses only the Python standard library and binds to `127.0.0.1`. It rejects
requests with a foreign `Host` header and requires a custom header on every write, so other
websites cannot drive it.

## Agent workflows

This repository includes ready-to-use instructions for **Cursor**
([`.cursor/commands`](.cursor/commands), [`.cursor/rules`](.cursor/rules)), **Claude Code**
([`CLAUDE.md`](CLAUDE.md), [`.claude/commands`](.claude/commands)) and **Codex and other agentic
CLIs** ([`AGENTS.md`](AGENTS.md)).

```text
/transcribe ~/Recordings/standup.m4a my-team
/minutes standup my-team
```

The agent runs the CLI for the audio work. It always dry-runs and asks before paying. It shows
you the clips to name speakers, writes the minutes with **its own model** from
`open-minutes prompt`, self-checks them against the rules, and exports `.docx`. Transcription is
the only API cost.

## Profiles

A profile keeps one team's data outside the repository (default `~/.open-minutes/profiles/<name>/`;
override with `--profiles-dir` or `OPEN_MINUTES_PROFILES_DIR`, or use a gitignored `./profiles/`):

```text
my-team/
  context.md          background, cast, terminology (passed to the minutes model)
  glossary.json       {"rules": [{"wrong": ["post grass"], "right": "Postgres"}]}  (or glossary.yaml)
  template.md         optional; falls back to the built-in template
  speakers/           Name.wav voice clips (2-10 s); extra clips in speakers/Name/
  meetings/<stem>/    meeting.json, transcript, speaker-map.json, repair log, minutes .md/.docx
  .cache/<stem>/      staged audio parts, cached API responses, voice-id clips
```

The built-in template has these sections: Meeting Details, Attendees, Agenda, Summary, Topics
Discussed (with timestamps), Decisions Made, Next Steps / Action Plan, and Open Questions.

## How it works

```text
recording ─► plan equal ≤20-min parts ─► stream-copy cut (Opus 16 kHz only if a part > 24 MB)
          ─► concurrent requests + backoff, cached per part (stem + part + provider + voice-reference hash)
          ─► collapse filler loops ─► fold phantom speakers into "Unclear" ─► rebase timestamps, label "A (part 2)"
          ─► meeting.json ─► speaker map ─► merge paragraphs ─► glossary repair + diff log ─► transcript
          ─► anti-hallucination minutes prompt ─► OpenAI / Anthropic / Gemini or your IDE ─► .md + .docx
```

The minutes prompt forbids invented metadata (`[TO BE CONFIRMED]`), marks inferences
`*(inferred)*`, requires `[HH:MM:SS]` citations, separates discussion from explicit decisions,
requires owned and verifiable actions, and allows no generation footer.

The reasoning behind each step is in **[docs/design-decisions.md](docs/design-decisions.md)**. It
covers the dual 25 MB / 25-minute ceilings, stream copy before Opus, the cache key design, why the
diarize model needs glossary post-processing, the four-reference cap and cross-part label drift,
and the local vs hosted architecture.

## Development

```bash
pip install -e ".[dev]"
pytest                    # chunk planning, cache keys, rebasing, folding, glossary, docx, CLI, local UI
ruff check src tests

cd web && npm ci && npm run typecheck && npm test && npm run build
```

CI runs pytest on Linux, macOS and Windows (Python 3.11 to 3.13) with real ffmpeg, plus the web
typecheck, tests and production build.

The demo meeting is synthetic. [`examples/demo/generate_demo_audio.py`](examples/demo/generate_demo_audio.py)
rebuilds it from `script.json` with Piper TTS and the multi-speaker
`en_US-libritts_r-medium` voice, which was trained on LibriTTS-R (CC BY 4.0). All names and the
"Fernleaf" product are fictional.

## License

[MIT](LICENSE)
