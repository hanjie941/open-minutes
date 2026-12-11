---
description: Transcribe a meeting recording with open-minutes (dry run, approval, speaker naming)
argument-hint: <audio-file-or-folder> [profile]
---

Transcribe the recording at `$1` using profile `$2` (if no profile is given, run
`open-minutes profile list` and ask which one to use, or offer `open-minutes profile init <name>`).

Follow the "Workflow: transcribe" section of `AGENTS.md` exactly:

1. Run `open-minutes transcribe "$1" --profile <profile> --dry-run`. Report duration, parts,
   cached parts and estimated cost. If the dry run reports a speaker-reference problem, explain it
   and suggest `--speaker-refs`.
2. **Stop and ask the user to approve the cost.** Do not continue without an explicit yes.
3. Run the same command without `--dry-run`.
4. Run `open-minutes extract-clips <stem> --profile <profile> --json`. Show a table of label, clip
   path, timestamps, quote and suggestion, and ask the user to listen and name each speaker.
5. Save the confirmed names to the meeting's `speaker-map.json` and run
   `open-minutes render <stem> --profile <profile>`. Offer to promote verified clips with
   `open-minutes speakers add`.
6. Summarise: transcript path, repair-log highlights, and suggest `/minutes <stem> <profile>`.
