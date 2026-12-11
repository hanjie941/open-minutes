---
description: Write meeting minutes from an open-minutes transcript using your own model (no API cost)
argument-hint: <meeting-stem-or-transcript> [profile]
---

Write minutes for `$1` using profile `$2`. Follow the "Workflow: minutes" section of `AGENTS.md`:

1. Run `open-minutes prompt "$1" --profile <profile> -o <meeting-dir>/<stem>.prompt.md` and read it.
2. Treat the `<system>` block as binding rules and the `<user>` block as your inputs.
3. Write `<meeting-dir>/<stem>.minutes.md` following the template.
4. Run the self-check list from `AGENTS.md` (no invented metadata, `*(inferred)*`, real
   `[HH:MM:SS]` citations, explicit decisions only, owned actions, no footer) and fix anything
   that fails.
5. Run `open-minutes export-docx <meeting-dir>/<stem>.minutes.md`.
6. Report both file paths and list every `[TO BE CONFIRMED]` item the user should fill in.
