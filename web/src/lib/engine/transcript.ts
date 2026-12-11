import { formatTimestamp } from "./time";
import type { Segment } from "./types";

export function renderTranscriptForPrompt(segments: Segment[]): string {
  const lines: string[] = [];
  for (const s of segments) {
    lines.push(`[${formatTimestamp(s.start)} - ${formatTimestamp(s.end)}] Speaker ${s.speaker}`, s.text, "");
  }
  return lines.join("\n");
}
