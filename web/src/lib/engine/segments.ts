import { collapseWithStats } from "./text";
import { UNCLEAR, UNKNOWN, type ChunkInfo, type Segment } from "./types";

export const ARTIFACT_MIN_SECONDS = 5.0;
export const MERGE_GAP_SECONDS = 3.0;

export interface ExtractResult {
  segments: Segment[];
  collapsedLoops: number;
}

function asNumber(value: unknown): number {
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
}

export function extractSegmentsWithStats(response: unknown): ExtractResult {
  const raw =
    response && typeof response === "object" && Array.isArray((response as { segments?: unknown }).segments)
      ? ((response as { segments: unknown[] }).segments)
      : [];
  const segments: Segment[] = [];
  let collapsedLoops = 0;
  for (const item of raw) {
    if (!item || typeof item !== "object") continue;
    const rec = item as Record<string, unknown>;
    const { text, loops } = collapseWithStats(String(rec.text ?? "").trim());
    if (!text) continue;
    collapsedLoops += loops;
    const speaker = typeof rec.speaker === "string" && rec.speaker.trim() ? rec.speaker : UNKNOWN;
    segments.push({ speaker, start: asNumber(rec.start), end: asNumber(rec.end), text });
  }
  return { segments, collapsedLoops };
}

/** Reads OpenAI `diarized_json` (or any `{segments:[...]}` payload) into clean segments. */
export function extractSegments(response: unknown): Segment[] {
  return extractSegmentsWithStats(response).segments;
}

export function talkTimeByLabel(segments: Segment[]): Map<string, number> {
  const totals = new Map<string, number>();
  for (const s of segments) totals.set(s.speaker, (totals.get(s.speaker) ?? 0) + (s.end - s.start));
  return totals;
}

/** Relabels low-talk-time phantom speakers as "Unclear". */
export function suppressArtifactSpeakers(
  segments: Segment[],
  protectedNames: Iterable<string> = [],
): { segments: Segment[]; folded: number } {
  const keep = new Set(protectedNames);
  const fold = new Set<string>();
  for (const [label, total] of talkTimeByLabel(segments)) {
    if (!keep.has(label) && label !== UNCLEAR && total < ARTIFACT_MIN_SECONDS) fold.add(label);
  }
  return {
    segments: segments.map((s) => (fold.has(s.speaker) ? { ...s, speaker: UNCLEAR } : s)),
    folded: fold.size,
  };
}

/** Shifts a chunk's timestamps onto the full timeline and part-qualifies unknown labels. */
export function rebaseSegments(segments: Segment[], chunk: ChunkInfo, knownNames: Iterable<string> = []): Segment[] {
  if (chunk.total === 1) return segments;
  const known = new Set([...knownNames, UNCLEAR]);
  return segments.map((s) => ({
    ...s,
    start: s.start + chunk.startOffset,
    end: s.end + chunk.startOffset,
    speaker: known.has(s.speaker) ? s.speaker : `${s.speaker} (part ${chunk.index})`,
  }));
}

export function mergeSameSpeaker(segments: Segment[], maxGap = MERGE_GAP_SECONDS): Segment[] {
  const merged: Segment[] = [];
  for (const s of segments) {
    const prev = merged[merged.length - 1];
    if (prev && prev.speaker === s.speaker && s.start - prev.end <= maxGap) {
      merged[merged.length - 1] = { ...prev, end: s.end, text: `${prev.text} ${s.text}` };
    } else {
      merged.push({ ...s });
    }
  }
  return merged;
}

export function applySpeakerMap(
  segments: Segment[],
  map: Record<string, string>,
): { segments: Segment[]; unmatched: string[] } {
  const labels = new Set(segments.map((s) => s.speaker));
  const unmatched = Object.keys(map).filter((k) => !labels.has(k));
  return {
    segments: segments.map((s) => (Object.hasOwn(map, s.speaker) ? { ...s, speaker: map[s.speaker]! } : s)),
    unmatched,
  };
}

export function uniqueLabels(segments: Segment[]): string[] {
  return [...new Set(segments.map((s) => s.speaker))];
}
