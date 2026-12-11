import {
  extractSegmentsWithStats,
  planCuts,
  rebaseSegments,
  suppressArtifactSpeakers,
  type Segment,
} from "@/lib/engine";
import { blobToBase64, splitAudio, type AudioPart } from "@/lib/audio/process";
import { wavBytesFor } from "@/lib/audio/wav";
import { postJson, runPool, withRetry } from "./http";
import { OPENAI_OPAQUE_ERROR_HINT, verifyOpenAIKey } from "./openai";

export type TranscribeProvider = "openai" | "gemini";

export const TRANSCRIBE_DEFAULT_MODELS: Record<TranscribeProvider, string> = {
  openai: "gpt-4o-transcribe-diarize",
  gemini: "gemini-2.5-flash",
};

/** USD per audio minute. Gemini is an approximation from token pricing. */
export const TRANSCRIBE_PRICE_PER_MINUTE: Record<TranscribeProvider, number> = {
  openai: 0.006,
  gemini: 0.0025,
};

const MB = 1024 * 1024;
const SINGLE_MAX_SECONDS = 20 * 60;
const OPENAI_MAX_BYTES = 24 * MB;
const OPENAI_CHUNK_SECONDS = 600;
const GEMINI_MAX_REQUEST_BYTES = 18 * MB;
// Inline audio is base64-encoded (x4/3), so 16 kHz 16-bit WAV must stay under ~13.5 MB raw:
// 7 minutes is ~13.4 MB raw, ~17.9 MB encoded.
const GEMINI_CHUNK_SECONDS = 420;
const MAX_CONCURRENCY = 4;

const OPENAI_EXTENSIONS = /\.(flac|mp3|mp4|mpeg|mpga|m4a|ogg|wav|webm)$/i;
const GEMINI_MIME_TYPES = new Set([
  "audio/wav",
  "audio/x-wav",
  "audio/mp3",
  "audio/mpeg",
  "audio/aiff",
  "audio/aac",
  "audio/ogg",
  "audio/flac",
]);

export interface ReferenceClip {
  name: string;
  dataUrl: string;
  duration: number;
}

export interface PlannedPart {
  index: number;
  start: number;
  length: number;
}

export interface TranscriptionPlan {
  provider: TranscribeProvider;
  chunked: boolean;
  reason: string;
  parts: PlannedPart[];
  estimatedCost: number;
}

const base64Size = (bytes: number) => Math.ceil(bytes / 3) * 4;

export function planTranscription(
  provider: TranscribeProvider,
  file: { name: string; size: number; type: string },
  duration: number,
): TranscriptionPlan {
  const estimatedCost = (duration / 60) * TRANSCRIBE_PRICE_PER_MINUTE[provider];
  const chunkSeconds = provider === "openai" ? OPENAI_CHUNK_SECONDS : GEMINI_CHUNK_SECONDS;
  let reason = "";
  if (duration > SINGLE_MAX_SECONDS) reason = "longer than 20 minutes";
  else if (provider === "openai" && file.size > OPENAI_MAX_BYTES) reason = "larger than 24 MB";
  else if (provider === "openai" && !OPENAI_EXTENSIONS.test(file.name)) reason = "format not accepted by OpenAI";
  else if (provider === "gemini" && base64Size(file.size) >= GEMINI_MAX_REQUEST_BYTES) reason = "larger than Gemini's inline limit";
  else if (provider === "gemini" && !GEMINI_MIME_TYPES.has(file.type)) reason = "format not accepted inline by Gemini";

  if (!reason) {
    return { provider, chunked: false, reason: "sent as-is in one request", parts: [{ index: 1, start: 0, length: duration }], estimatedCost };
  }
  const cuts = planCuts(duration, chunkSeconds);
  return {
    provider,
    chunked: true,
    reason: `${reason}: re-encoded to 16 kHz mono WAV (~${(wavBytesFor(cuts[0]?.[1] ?? 0, 16_000) / MB).toFixed(1)} MB per part)`,
    parts: cuts.map(([start, length], i) => ({ index: i + 1, start, length })),
    estimatedCost,
  };
}

export type PartState = "queued" | "uploading" | "retrying" | "done" | "error";

export interface PartProgress extends PlannedPart {
  state: PartState;
  message?: string;
}

export interface TranscribeOptions {
  provider: TranscribeProvider;
  apiKey: string;
  model: string;
  file: File;
  duration: number;
  plan: TranscriptionPlan;
  references: ReferenceClip[];
  signal?: AbortSignal;
  onPreparing?: (preparing: boolean) => void;
  onPart?: (progress: PartProgress) => void;
}

export interface TranscribeResult {
  segments: Segment[];
  folded: number;
  collapsedLoops: number;
  parts: number;
}

export async function transcribeOpenAI(
  blob: Blob,
  filename: string,
  apiKey: string,
  model: string,
  references: ReferenceClip[],
  signal?: AbortSignal,
): Promise<unknown> {
  const form = new FormData();
  form.append("file", blob, filename);
  form.append("model", model);
  form.append("response_format", "diarized_json");
  form.append("chunking_strategy", "auto");
  for (const ref of references.slice(0, 4)) {
    form.append("known_speaker_names[]", ref.name);
    form.append("known_speaker_references[]", ref.dataUrl);
  }
  return postJson(
    "OpenAI",
    "https://api.openai.com/v1/audio/transcriptions",
    { headers: { Authorization: `Bearer ${apiKey}` }, body: form, signal },
    OPENAI_OPAQUE_ERROR_HINT,
  );
}

const GEMINI_TRANSCRIBE_PROMPT = `Transcribe this meeting recording verbatim with speaker diarization.
- Label speakers "A", "B", "C", ... in order of first appearance. Use the same label for the same voice throughout.
- Give "start" and "end" in seconds (decimals allowed), relative to the start of this audio clip.
- Start a new segment whenever the speaker changes or after a pause longer than about two seconds.
- "text" must be the exact words spoken: do not summarise, translate, correct or omit filler words.
Return only JSON that matches the response schema.`;

const GEMINI_SEGMENT_SCHEMA = {
  type: "OBJECT",
  properties: {
    segments: {
      type: "ARRAY",
      items: {
        type: "OBJECT",
        properties: {
          speaker: { type: "STRING" },
          start: { type: "NUMBER" },
          end: { type: "NUMBER" },
          text: { type: "STRING" },
        },
        required: ["speaker", "start", "end", "text"],
        propertyOrdering: ["speaker", "start", "end", "text"],
      },
    },
  },
  required: ["segments"],
};

export function geminiText(response: unknown): string {
  const parts = (response as { candidates?: { content?: { parts?: { text?: string; thought?: boolean }[] } }[] })
    ?.candidates?.[0]?.content?.parts;
  return (parts ?? [])
    .filter((p) => !p.thought && typeof p.text === "string")
    .map((p) => p.text)
    .join("");
}

export async function transcribeGemini(blob: Blob, apiKey: string, model: string, signal?: AbortSignal): Promise<unknown> {
  const data = await blobToBase64(blob);
  const body = {
    contents: [
      {
        role: "user",
        parts: [{ text: GEMINI_TRANSCRIBE_PROMPT }, { inlineData: { mimeType: blob.type || "audio/wav", data } }],
      },
    ],
    generationConfig: { responseMimeType: "application/json", responseSchema: GEMINI_SEGMENT_SCHEMA, temperature: 0 },
  };
  const response = await postJson(
    "Gemini",
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
    { headers: { "x-goog-api-key": apiKey, "Content-Type": "application/json" }, body: JSON.stringify(body), signal },
  );
  const text = geminiText(response);
  try {
    return JSON.parse(text);
  } catch {
    throw new Error("Gemini returned a response that is not valid JSON. Try again or switch model.");
  }
}

/** Full BYOK transcription: optional chunking, per-part artifact folding, rebasing onto one timeline. */
export async function transcribe(opts: TranscribeOptions): Promise<TranscribeResult> {
  const { plan, provider, references } = opts;
  const refNames = references.map((r) => r.name);
  if (provider === "openai") await verifyOpenAIKey(opts.apiKey, opts.signal);

  let parts: AudioPart[];
  if (plan.chunked) {
    opts.onPreparing?.(true);
    try {
      parts = await splitAudio(opts.file, opts.duration, provider === "openai" ? OPENAI_CHUNK_SECONDS : GEMINI_CHUNK_SECONDS);
    } finally {
      opts.onPreparing?.(false);
    }
  } else {
    parts = [{ index: 1, total: 1, startOffset: 0, length: opts.duration, blob: opts.file, filename: opts.file.name }];
  }

  const report = (part: AudioPart, state: PartState, message?: string) =>
    opts.onPart?.({ index: part.index, start: part.startOffset, length: part.length, state, message });

  const tasks = parts.map((part) => async () => {
    report(part, "uploading");
    try {
      const response = await withRetry(
        () =>
          provider === "openai"
            ? transcribeOpenAI(part.blob, part.filename, opts.apiKey, opts.model, references, opts.signal)
            : transcribeGemini(part.blob, opts.apiKey, opts.model, opts.signal),
        {
          signal: opts.signal,
          onRetry: (attempt, delay, err) =>
            report(part, "retrying", `${err.message} — retry ${attempt} in ${Math.round(delay / 1000)} s`),
        },
      );
      const { segments, collapsedLoops } = extractSegmentsWithStats(response);
      const suppressed = suppressArtifactSpeakers(segments, refNames);
      const rebased = rebaseSegments(suppressed.segments, part, refNames);
      report(part, "done", `${segments.length} segments`);
      return { segments: rebased, folded: suppressed.folded, collapsedLoops };
    } catch (err) {
      report(part, "error", (err as Error).message);
      throw err;
    }
  });

  const results = await runPool(tasks, MAX_CONCURRENCY);
  return {
    segments: results.flatMap((r) => r.segments),
    folded: results.reduce((n, r) => n + r.folded, 0),
    collapsedLoops: results.reduce((n, r) => n + r.collapsedLoops, 0),
    parts: parts.length,
  };
}
