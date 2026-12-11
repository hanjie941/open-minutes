# CLAUDE.md

Guidance for Claude Code in this repository. The full agent workflow lives in
[`AGENTS.md`](AGENTS.md); read it first. Slash commands:

- `/transcribe <audio> [profile]`: dry run, wait for cost approval, transcribe, then name speakers.
- `/minutes <meeting-stem> [profile]`: write minutes with your own model from `open-minutes prompt`.

Key rules:

- Always run `open-minutes transcribe ... --dry-run` first and get explicit approval before any
  paid transcription.
- Speaker names come only from the user listening to clips (`open-minutes extract-clips --json`),
  never from guesses.
- Minutes follow the `<system>` rules printed by `open-minutes prompt`: `[TO BE CONFIRMED]` for
  unknown metadata, `*(inferred)*` for inferences, `[HH:MM:SS]` citations, decisions separated from
  discussion, owned actions, no footer.
- Never print or commit API keys, recordings, or profile data.

Development: `pip install -e ".[dev]" && pytest && ruff check src tests`; web: `cd web && npm ci && npm run typecheck && npm run build`.
