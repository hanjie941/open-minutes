# Transcribe a meeting with open-minutes

Transcribe the recording the user names (ask for the path and profile if missing; list profiles
with `open-minutes profile list`). Follow the "Workflow: transcribe" section of `AGENTS.md`:

1. `open-minutes transcribe "<audio>" --profile <profile> --dry-run` and report duration, parts,
   cached parts and estimated cost. Explain any speaker-reference error and suggest `--speaker-refs`.
2. **Stop and wait for the user to approve the cost.** Never transcribe without an explicit yes.
3. Run the same command without `--dry-run`.
4. `open-minutes extract-clips <stem> --profile <profile> --json`: show label, clip path,
   timestamps, quote and suggestion for each unnamed speaker, and ask the user to listen and name them.
5. Write the confirmed names to the meeting's `speaker-map.json`, then
   `open-minutes render <stem> --profile <profile>` (free). Offer `open-minutes speakers add` for verified clips.
6. Summarise the transcript path and glossary repair log, and suggest the `minutes` command next.
