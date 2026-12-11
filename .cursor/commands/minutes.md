# Write meeting minutes with open-minutes (no extra API cost)

Write minutes for the meeting the user names, with your own model. Follow the
"Workflow: minutes" section of `AGENTS.md`:

1. `open-minutes prompt <stem> --profile <profile> -o <meeting-dir>/<stem>.prompt.md`, then read it.
2. The `<system>` block is binding; the `<user>` block holds template, context, glossary and transcript.
3. Write `<meeting-dir>/<stem>.minutes.md` following the template.
4. Self-check: `[TO BE CONFIRMED]` for unknown metadata, `*(inferred)*` on inferences, every
   `[HH:MM:SS]` exists in the transcript, only explicit decisions under "Decisions Made", actions
   have owners/dates or `[TO BE CONFIRMED]`, no invented names for `A (part 2)` / `Unclear`, no footer.
5. `open-minutes export-docx <meeting-dir>/<stem>.minutes.md`.
6. Report both paths and list the `[TO BE CONFIRMED]` items for the user.
