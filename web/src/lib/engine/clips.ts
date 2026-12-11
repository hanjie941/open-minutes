import type { Clip, Segment } from "./types";

export const CLIP_MAX_SECONDS = 8;
export const CLIP_MIN_SECONDS = 6;
export const QUOTE_MAX_CHARS = 220;

export function truncateQuote(text: string, max = QUOTE_MAX_CHARS): string {
  return text.length <= max ? text : `${text.slice(0, max - 1).trimEnd()}…`;
}

/** Picks a representative audio clip for a speaker label from merged segments. */
export function chooseClip(segments: Segment[], label: string): Clip | null {
  let bestIndex = -1;
  let bestDuration = -Infinity;
  segments.forEach((s, i) => {
    const d = s.end - s.start;
    if (s.speaker === label && d > bestDuration) {
      bestIndex = i;
      bestDuration = d;
    }
  });
  const seg = segments[bestIndex];
  if (!seg) return null;

  const duration = seg.end - seg.start;
  let length = Math.min(CLIP_MAX_SECONDS, duration);
  if (duration < CLIP_MIN_SECONDS) {
    const next = segments.slice(bestIndex + 1).find((s) => s.speaker !== label);
    const extended = next
      ? Math.min(CLIP_MIN_SECONDS, next.start - seg.start)
      : Math.min(CLIP_MIN_SECONDS, duration + 1.5);
    length = Math.max(extended, duration);
  }
  return { label, start: seg.start, end: seg.start + length, quote: truncateQuote(seg.text) };
}
