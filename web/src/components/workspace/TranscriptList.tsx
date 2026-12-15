"use client";

import { formatTimestamp, type Segment } from "@/lib/engine";
import type { ClipPlayer } from "@/lib/useClipPlayer";
import { Badge, cx, PlayIcon } from "../ui";

export function TranscriptList({
  segments,
  player,
  colorFor,
  idPrefix,
}: {
  segments: Segment[];
  player: ClipPlayer;
  colorFor: (speaker: string) => string;
  idPrefix: string;
}) {
  return (
    <ol className="divide-y divide-zinc-100">
      {segments.map((s, i) => {
        const id = `${idPrefix}-${i}`;
        const playing = player.playingId === id;
        return (
          <li key={id} className={cx("group flex gap-3 px-4 py-3 sm:px-5", playing && "bg-indigo-50/50")}>
            <button
              type="button"
              onClick={() => player.toggle(id, s.start, s.end)}
              aria-label={`${playing ? "Stop" : "Play"} line at ${formatTimestamp(s.start)}`}
              className={cx(
                "mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ring-1 ring-inset transition-colors",
                playing
                  ? "bg-indigo-600 text-white ring-indigo-600"
                  : "text-zinc-400 ring-zinc-200 hover:text-indigo-600 hover:ring-indigo-300",
              )}
            >
              <PlayIcon playing={playing} />
            </button>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className={colorFor(s.speaker)}>{s.speaker}</Badge>
                <span className="font-mono text-xs text-zinc-500">
                  {formatTimestamp(s.start)} – {formatTimestamp(s.end)}
                </span>
              </div>
              <p className="mt-1 text-sm leading-relaxed text-zinc-800">{s.text}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
