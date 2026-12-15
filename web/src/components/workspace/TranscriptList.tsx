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
    <ol className="divide-y divide-line">
      {segments.map((s, i) => {
        const id = `${idPrefix}-${i}`;
        const playing = player.playingId === id;
        return (
          <li key={id} className={cx("group flex gap-3 px-4 py-3 sm:px-5", playing && "bg-subtle")}>
            <button
              type="button"
              onClick={() => player.toggle(id, s.start, s.end)}
              aria-label={`${playing ? "Stop" : "Play"} line at ${formatTimestamp(s.start)}`}
              className={cx(
                "mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ring-1 ring-inset transition-colors",
                playing
                  ? "bg-primary text-primary-fg ring-primary"
                  : "text-fg-muted ring-line hover:text-fg hover:ring-fg-muted",
              )}
            >
              <PlayIcon playing={playing} />
            </button>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className={colorFor(s.speaker)}>{s.speaker}</Badge>
                <span className="font-mono text-xs text-fg-muted">
                  {formatTimestamp(s.start)} – {formatTimestamp(s.end)}
                </span>
              </div>
              <p className="mt-1 text-sm leading-relaxed text-fg">{s.text}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
