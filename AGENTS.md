# AGENTS.md

Instructions for AI coding agents (OpenAI Codex, Cursor, Claude Code, and other agentic CLIs)
working in this repository, either **using** open-minutes to produce meeting minutes or
**developing** it.

## Using open-minutes inside an agent session (zero extra LLM cost)

The CLI does the parts that need audio processing or an audio API; **you** (the agent) write the
minutes with your own model, so the user pays nothing beyond transcription.

### Setup (once)

```bash
pip install -e .            # or: pip install open-minutes
ffmpeg -version             # required; install it if missing
open-minutes profile list   # pick or create a profile
open-minutes profile init <name>              # new, empty profile
open-minutes profile init demo --from examples/demo   # demo profile
```

Transcription needs `OPENAI_API_KEY` (or `GEMINI_API_KEY` with `--provider gemini`) in the
environment or a `.env` file. Never print, log, or commit a key.

### Workflow: transcribe

1. **Dry run first, always.** `open-minutes transcribe "<audio>" --profile <name> --dry-run`
   Show the user the duration, parts and estimated cost. **Do not run the real transcription until
   the user explicitly approves the cost.** The dry run also validates voice references
   (`--speaker-refs "A,B"` when the library has more than four clips) and `--speaker-map` files.
2. Run it: `open-minutes transcribe "<audio>" --profile <name>` (same flags, without `--dry-run`).
   Responses are cached per part; re-runs are free. Never pass `--ignore-cache` unless asked.
3. Name speakers: `open-minutes extract-clips <stem> --profile <name> --json`
   Present each clip to the user as: label, clip path, `[start - end]`, the quote, and any
   suggestion. Ask the user to listen and say who each one is. **Never guess names from what
   people say; a suggestion from local voice matching is a hint, not an identification.**
4. Write the confirmed names to `<profiles>/<name>/meetings/<stem>/speaker-map.json`, e.g.
   `{"A": "Maya", "B (part 2)": "Daniel"}`, then `open-minutes render <stem> --profile <name>`
   (free). If the user verified a clip, offer `open-minutes speakers add <clip> --name "<Name>" --profile <name>`.
5. Mention the glossary repair log (`<stem>.repair-log.txt`) so the user can audit replacements.

### Workflow: minutes

1. `open-minutes prompt <stem> --profile <name> -o <meeting-dir>/<stem>.prompt.md`
2. Read that file. The `<system>` block is your rule set; follow it exactly. The `<user>` block
   holds the template, context, glossary and transcript.
3. Write the minutes to `<meeting-dir>/<stem>.minutes.md` in Markdown, using the template.
4. Self-check before saving:
   - Every date, time, location or role not in the transcript/context is `[TO BE CONFIRMED]`.
   - Inferences are marked `*(inferred)*`.
   - Every topic, decision and action cites a `[HH:MM:SS]` timestamp that exists in the transcript.
   - "Decisions Made" holds only explicitly agreed decisions; proposals go elsewhere.
   - Actions have an owner and due date or `[TO BE CONFIRMED]`.
   - Unidentified labels (`A (part 2)`, `Unclear`) are not given invented names.
   - No footer, disclaimer or model credit.
5. `open-minutes export-docx <meeting-dir>/<stem>.minutes.md` to produce the Word file.

If the user prefers an API model instead: `open-minutes minutes <stem> --profile <name> --provider openai|anthropic|gemini`.

## Developing open-minutes

- Python 3.11+, package in `src/open_minutes`, tests in `tests/`. `pip install -e ".[dev]"`, then
  `pytest` and `ruff check src tests`. Tests must not hit the network; use fakes.
- Web app in `web/` (Next.js App Router, TypeScript, Tailwind): `cd web && npm ci && npm run typecheck && npm test && npm run build`.
- The TypeScript engine in `web/src/lib/engine/` mirrors `src/open_minutes/segments.py` and
  `glossary.py`; change both together and keep their tests in step.
- Never commit recordings, profiles, `.env`, or any real names or company data. The demo cast
  and the "Fernleaf" product are fictional.
- Read `docs/design-decisions.md` before changing chunking, caching or speaker handling.
