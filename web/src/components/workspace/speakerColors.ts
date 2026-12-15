import { UNCLEAR } from "@/lib/engine";

const PALETTE = [
  "bg-indigo-50 text-indigo-700 ring-indigo-200",
  "bg-emerald-50 text-emerald-700 ring-emerald-200",
  "bg-amber-50 text-amber-800 ring-amber-200",
  "bg-sky-50 text-sky-700 ring-sky-200",
  "bg-rose-50 text-rose-700 ring-rose-200",
  "bg-violet-50 text-violet-700 ring-violet-200",
  "bg-teal-50 text-teal-700 ring-teal-200",
  "bg-orange-50 text-orange-700 ring-orange-200",
];

const NEUTRAL = "bg-zinc-100 text-zinc-600 ring-zinc-200";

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
