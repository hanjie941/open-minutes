# Design decisions

This document records the engineering trade-offs behind open-minutes: what the constraints are,
what was chosen, and what was given up. It is written for contributors and for anyone evaluating
whether the tool's behaviour can be trusted.

---

## 1. Two ceilings: 25 MB per upload *and* ~25 minutes per request

The OpenAI transcription endpoint rejects uploads over 25 MB. The diarizing model
(`gpt-4o-transcribe-diarize`) additionally rejects a single request carrying more than roughly
25 minutes of audio. These are independent limits:

| Fix | Beats the size limit | Beats the duration limit |
|-----|:---:|:---:|
| Re-encode to a lower bitrate | yes | **no** |
| Cut into shorter parts | usually | yes |

So any recording longer than one chunk **must** be cut, and re-encoding is only a fallback for a
part that is still too large after cutting.

**Chunk length.** The default cap is 20 minutes, not 25. The server measures the *decoded*
duration, which can differ from the container's advertised duration by several seconds (VBR
headers, AAC priming), so cutting at the limit occasionally fails. Five minutes of headroom costs
nothing: billing is per minute of audio, not per request.

**Equal spans.** `plan_cuts()` uses the smallest part count that keeps every span under the cap
and then divides the recording *equally*. A 41-minute meeting becomes three 13.7-minute parts,
not 20 + 20 + 1. A one-minute stub part gives diarization almost nothing to work with (it sees
one or two voices, labels them "A"/"B", and those labels mean nothing relative to the other
parts). Equal spans keep every request comparably informative. A `1e-9` epsilon stops an exact
multiple (2400 s / 1200 s) from becoming an extra part because of floating-point noise, and the
last span absorbs any residue so the parts tile the recording exactly.

**Upload headroom.** The size target is 24 MB rather than 25 because multipart encoding adds
overhead on top of the raw file.

## 2. Stream copy first, Opus only as a fallback

Each part is first cut with `ffmpeg -c:a copy`: no decode, no re-encode, so the audio is
bit-identical to the source and the cut takes well under a second even for long recordings.
Seeking with `-ss` *before* `-i` is fast and, for a stream copy, accurate to one audio frame
(~23 ms for AAC), which is irrelevant at transcript resolution.

Only when a copied part is still at or above 24 MB (typically WAV or high-bitrate video audio)
is it re-encoded, down a ladder of mono 16 kHz Opus bitrates: 24, 20, 16, then 12 kbps. The first
bitrate whose *projected* size fits is tried first, and the ladder continues if the real file
overshoots. 16 kHz is used because the models resample to 16 kHz internally, so anything higher
is wasted bytes; 24 kbps mono Opus is effectively transparent for speech recognition, and
12 kbps is the floor before accuracy measurably drops. Re-encoding is a lossy, last-resort
step, and the transcript header records exactly how each part was sent.

When a recording fits both limits it is uploaded untouched, with no intermediate file at all.

## 3. Cache key design

Every part costs money. A run that dies on part 5 must not lose parts 1-4, and renaming a
speaker or fixing a glossary entry must never require paying again. Each part's raw API response
is cached at:

```
<work-dir>/<stem>/<stem>.part<NN>.<variant>.json
```

The **variant** captures everything that changes what the API would return for the same audio:

- **Speaker references.** Supplying named voice clips changes the labels that come back, so an
  anonymous result must never be served to a run that supplied names (or the reverse). The
  variant is `anon` or `named-<digest>`, where the digest is SHA-1 over the *sorted*
  `(name, sha256(clip bytes))` pairs, truncated to 8 hex characters. Sorting makes the key
  independent of argument order and machine; hashing clip *content* (not only names) means a
  re-recorded reference clip correctly invalidates the cache.
- **Provider and model.** OpenAI is the default and keeps the short `anon` / `named-…` form;
  any other provider/model is prefixed (`gemini-gemini-2-5-flash.anon`) so their outputs never mix.

Staleness is decided by modification time: a cached response older than the source recording,
or older than the staged part it was made from, is ignored, because its timestamps were measured
against different audio. Writes go to a temporary file and are renamed into place, so a crash
can never leave a half-written JSON that would later be trusted.

**Re-using cut boundaries.** If a recording was already cut (say, with an older chunk length),
those boundaries are recovered from the staged parts on disk and re-used. Re-planning into new
equal spans would change every part's audio, miss every cache entry, and charge for the meeting
again. A partial set of staged parts, or parts whose durations don't add up to the recording,
is ignored and the recording is re-planned.

**Re-render without the API.** After transcription the cleaned, rebased segments are saved as
`meetings/<stem>/meeting.json`. Speaker naming, glossary repair and rendering all read that file,
which is why `open-minutes render` and the UI's "Apply names" are free and instant.

*Trade-off:* the key is the recording's file **stem**, so two different recordings with the same
file name in the same profile would collide (the mtime check catches the common case of a
replaced file). Profiles keep this rare in practice; a content hash of the whole source would be
stricter but would require reading multi-hundred-megabyte files on every run.

## 4. Why `gpt-4o-transcribe-diarize` needs glossary post-processing

The diarize model takes **no prompt and no vocabulary hints**: product names, acronyms and
people's names come back spelled however they sounded ("fern leaf", "post grass", "Q A").

Options considered:

1. *Ask the minutes LLM to fix spellings.* Works sometimes, but is non-deterministic,
   un-auditable, and invites the model to "correct" things that were said correctly.
2. *A separate, prompted transcription pass.* Doubles the cost and loses diarization.
3. **A deterministic glossary with a diff log** (chosen).

Each profile's `glossary.json` (or `.yaml`) lists `wrong -> right` rules. Matching is
case-insensitive by default (opt-in `case_sensitive` for acronyms like `Q A -> QA` that would
otherwise over-match), whole-word with Unicode-aware boundaries (so `cafe` does not touch
`cafeé`), and tolerant of variable whitespace inside a phrase. Rules run longest-first so a long
phrase is repaired before a shorter rule could split it. A match that already equals the correct
spelling is not counted as a change.

Every replacement is logged with timestamp, speaker and surrounding context
(`...weekly sync for the [-fern leaf-]{+Fernleaf+} mobile app...`), so a human can audit
exactly what the tool changed. The authoritative spellings are also passed to the minutes prompt.

Repair runs **after** speaker naming and paragraph merging, so log entries point at the
paragraphs a reader actually sees, and a phrase split across two raw segments of the same
speaker can still be matched.

## 5. The four-reference cap and cross-part label drift

Diarization only guarantees that "A" means the same person *within one request*. In a three-part
recording, "A" in part 1 and "A" in part 2 may be different people, and the same person may be
"C" in part 3. open-minutes therefore namespaces anonymous labels by part (`A (part 2)`), and the
transcript header warns that labels do not carry across parts.

The API can pair up to **four** named voice reference clips (2-10 s each) with a request; names
from references *do* hold across parts. But four is a hard cap, and large meetings have more
people. Rather than silently sending the first four alphabetically (which would name some
attendees and render the rest as anonymous letters that read like different people), the tool
refuses and asks the user to pick, via `--speaker-refs`, the four people whose attribution
matters most. This check runs during `--dry-run`, before anything is spent.

Everyone else is named by ear:

- **`extract-clips`** cuts one 6-8 s WAV per unnamed label (`p<part>-<label>.wav`). It chooses
  the speaker's *longest* merged run (least likely to overlap someone else), caps it at 8 s, and
  if the run is shorter than 6 s extends it only into the silence before the next speaker,
  never across them. Clips use `-ss` *after* `-i`: ffmpeg decodes from the start and discards up
  to the seek point, so the clip begins on the exact sample rather than the nearest packet. It
  is slower, but clips are seconds long and a listener needs accuracy. Each clip comes with its
  timestamps and a representative quote.
- **Speaker maps** (`{"A (part 2)": "Daniel"}`) are applied at render time, so a correction costs
  nothing. Keys that match no label are reported (usually a typo, or labels that shifted after a
  re-transcription). Mapping two part labels to the same name and then merging produces one
  continuous speaker across the part boundary.
- **Optional local embeddings** (`pip install "open-minutes[embeddings]"`) compare each clip
  against *every* clip in the profile's `speakers/` library on CPU, solving both the four-clip cap
  (the library can hold any number of people) and drift (each part's clip is matched
  independently). Each person is represented by the centroid of all their clips; promoted clips
  for an existing person go to `speakers/<Name>/` so they improve matching without pushing the
  API reference set past four. Only matches above a confidence threshold are pre-filled into
  `speaker-map.suggested.json`; weaker ones are shown as hints, and very weak ones are hidden.
  Nothing is applied without a person confirming it.

  The model is SpeechBrain's ECAPA-TDNN (VoxCeleb). `resemblyzer` was the first choice (small,
  bundled weights), but it depends on `webrtcvad`, which has no wheels and needs a C compiler,
  a poor fit for an *optional* extra on Windows. SpeechBrain/PyTorch ship wheels for every
  platform; audio is decoded through the ffmpeg binary the tool already requires, avoiding
  torchaudio's platform-specific I/O backends, and the model is cached with file copies rather
  than symlinks (symlinks need developer mode on Windows). The extra is never imported unless
  it is installed; without it, the CLI and UI show a one-line install hint.

## 6. Cleaning diarized output without inventing anything

- **Phantom speakers.** Over a long recording diarization sprays a few labels that hold a stray
  word or two. A label with under 5 s of speech in a part is folded into a single `Unclear`
  label: the words are kept, but attributing them to an invented fourth participant would be a
  fabrication. Labels named by a voice reference are never folded.
- **Repetition loops.** ASR decoders occasionally loop and emit one filler word hundreds of
  times. Runs of the same word are collapsed to at most three copies, which removes the
  degenerate output while keeping a deliberate "no no no".
- **Paragraphs.** Consecutive segments from one speaker separated by 3 s or less are merged into
  one paragraph for readability.

## 7. Concurrency and retries

Parts are independent requests, so they run concurrently (default 10: a three-hour meeting in
one wave). Connection errors, 429s and 5xx responses retry with exponential backoff (5 s, 10 s);
other 4xx responses fail immediately because retrying a malformed request cannot succeed. Each
part writes its own cache file, so a partial failure keeps everything that succeeded, and
`--parts 2-4` lets a long recording be approved and paid for a few parts at a time.

## 8. Anti-hallucination minutes

The system prompt (`src/open_minutes/resources/minutes_system_prompt.md`, shared verbatim by the
CLI, the local UI, the IDE prompt and the web app) encodes rules that make minutes verifiable:
unknown metadata becomes `[TO BE CONFIRMED]` (rendered red and bold in `.docx`), inferences are
marked `*(inferred)*`, every topic/decision/action cites `[HH:MM:SS]`, decisions are only what was
explicitly agreed, actions need an owner and due date, unidentified labels are not given names,
and there is no generation footer. The output is post-processed to strip a wrapping code fence
or a trailing "generated by AI" line if a model adds one anyway.

## 9. Local vs hosted BYOK architecture

Both surfaces are BYOK: the user's key goes only to the provider they choose.

| | Local (CLI + `open-minutes ui`) | Hosted (`web/`, minutes.mrjacklee.com) |
|---|---|---|
| Audio processing | ffmpeg: stream copy, Opus fallback, exact clips | Web Audio: decode, downmix, resample to 16 kHz WAV in the browser |
| Chunking | 20-min parts, lossless where possible | Original file if <= 24 MB and <= 20 min; otherwise 10-min 16 kHz WAV parts (~19 MB each) for OpenAI, 7-min parts for Gemini (inline base64 adds a third) |
| Storage | Profiles, cache and meetings on disk; re-render forever for free | Nothing persisted; keys optionally in `sessionStorage` for the tab |
| Speaker naming | WAV clips; optional CPU embeddings | Plays `[start, end]` slices of the uploaded file in an `<audio>` element |
| Server | Python stdlib HTTP server on localhost | Static Next.js app with no API routes |

**Why the browser calls providers directly.** OpenAI, Anthropic (with the
`anthropic-dangerous-direct-browser-access` header) and Gemini all permit CORS requests, so the
hosted app needs no proxy, and therefore has no server that could log a key or a recording. It
also sidesteps Vercel's serverless request-body limit (~4.5 MB), which would make proxying audio
impossible anyway, and keeps the app within the Hobby plan. A Content-Security-Policy restricts
`connect-src` to the three provider origins.

**Why 10-minute WAV parts in the browser.** There is no ffmpeg in the browser without shipping
ffmpeg.wasm (~30 MB). Uncompressed 16-bit mono 16 kHz WAV is 1.92 MB per minute, so 10 minutes
(~19 MB) is the longest part that stays under the 24 MB upload target. More parts mean more
cross-part label drift, which is the price of a zero-install, zero-backend app; the local CLI
remains the better tool for long recordings.

**Error messages across CORS.** OpenAI does not attach CORS headers to *error* responses from its
transcription and chat endpoints, so a rejected key surfaces in the browser only as "Failed to
fetch". The web app therefore validates an OpenAI key once with `GET /v1/models` (which does
return CORS headers on errors) before spending anything, so a bad key shows the provider's real
message.

**Local UI hardening.** `open-minutes ui` binds to `127.0.0.1`, rejects requests whose `Host`
header is not localhost (DNS-rebinding protection), and requires a custom request header on
every write so a malicious web page cannot submit cross-site requests to it. It has no
dependencies beyond the base install, so users without any AI IDE get the full workflow with
`pip install open-minutes && open-minutes ui`.

**Zero-extra-LLM-cost IDE mode.** In Cursor, Claude Code or Codex, the agent runs the CLI for
the audio work and then writes the minutes with its *own* model from `open-minutes prompt`, so
the only API spend is transcription. The same rules and template apply, and the agent
instructions (`AGENTS.md`, `CLAUDE.md`, `.cursor/`, `.claude/`) add a self-check list and require
a dry run plus explicit approval before any paid call.
