import type { Cut } from "./types";

/** Python's round(): halves go to the nearest even integer. */
export function roundHalfEven(value: number): number {
  const floor = Math.floor(value);
  const diff = value - floor;
  if (diff > 0.5) return floor + 1;
  if (diff < 0.5) return floor;
  return floor % 2 === 0 ? floor : floor + 1;
}

export function formatTimestamp(seconds: number): string {
  const total = Math.max(0, roundHalfEven(Number.isFinite(seconds) ? seconds : 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
}

/** Splits `duration` into equal spans no longer than `chunkSeconds`; returns [start, length] pairs. */
export function planCuts(duration: number, chunkSeconds: number): Cut[] {
  if (duration <= 0) return [];
  if (chunkSeconds <= 0) throw new Error("chunkSeconds must be positive");
  if (duration <= chunkSeconds) return [[0, duration]];
  const count = Math.ceil(duration / chunkSeconds - 1e-9);
  const span = duration / count;
  const cuts: Cut[] = [];
  for (let i = 0; i < count; i++) {
    const start = i * span;
    cuts.push([start, i === count - 1 ? duration - start : span]);
  }
  return cuts;
}
