import { UNCLEAR } from "@/lib/engine";

const PALETTE = [
  "bg-indigo-50 text-indigo-700 ring-indigo-200 dark:bg-indigo-500/10 dark:text-indigo-300 dark:ring-indigo-500/30",
  "bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/30",
  "bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30",
  "bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-500/10 dark:text-sky-300 dark:ring-sky-500/30",
  "bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30",
  "bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-500/10 dark:text-violet-300 dark:ring-violet-500/30",
  "bg-teal-50 text-teal-700 ring-teal-200 dark:bg-teal-500/10 dark:text-teal-300 dark:ring-teal-500/30",
  "bg-orange-50 text-orange-700 ring-orange-200 dark:bg-orange-500/10 dark:text-orange-300 dark:ring-orange-500/30",
];

const NEUTRAL = "bg-muted text-fg-secondary ring-line";

/** Colour by original label so a speaker keeps its colour after being named. */
export function makeSpeakerColor(labels: string[], names: Record<string, string>) {
  const index = new Map<string, number>();
  labels.forEach((label, i) => {
    index.set(label, i);
    const name = names[label]?.trim();
    if (name && !index.has(name)) index.set(name, i);
  });
  return (speaker: string) => {
    if (speaker === UNCLEAR) return NEUTRAL;
    const i = index.get(speaker);
    return i === undefined ? NEUTRAL : PALETTE[i % PALETTE.length]!;
  };
}
