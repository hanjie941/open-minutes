"use client";

import { useId, useMemo } from "react";
import { chooseClip, formatTimestamp, talkTimeByLabel, type Segment } from "@/lib/engine";
import type { ClipPlayer } from "@/lib/useClipPlayer";
import { Badge, Button, Card, cx, DownloadIcon, inputClass, PlayIcon, StepHeader } from "../ui";

function formatTalkTime(seconds: number): string {
  const s = Math.round(seconds);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

export function SpeakersStep({
  segments,
  labels,
  referenceNames,
  names,
  onNameChange,
  suggestions,
  player,
  colorFor,
  onDownloadMap,
}: {
  segments: Segment[];
  labels: string[];
  referenceNames: string[];
  names: Record<string, string>;
  onNameChange: (label: string, name: string) => void;
  suggestions: string[];
  player: ClipPlayer;
  colorFor: (speaker: string) => string;
  onDownloadMap: () => void;
}) {
  const listId = useId();
  const talk = useMemo(() => talkTimeByLabel(segments), [segments]);
  const clips = useMemo(() => labels.map((label) => chooseClip(segments, label)), [segments, labels]);
  const used = new Set(Object.values(names).map((n) => n.trim()).filter(Boolean));
  const named = labels.filter((l) => names[l]?.trim()).length;

  return (
    <div>
      <StepHeader
        title="Name the speakers"
        description="Diarization gives anonymous labels. Each card plays that speaker's most representative clip from your recording so you can tell who is who. Names are applied with the same speaker-map logic as the CLI."
        actions={
          <Button onClick={onDownloadMap} disabled={!named}>
            <DownloadIcon /> Speaker map (.json)
          </Button>
        }
      />
      {referenceNames.length > 0 && (
        <p className="mb-4 text-sm text-fg-secondary">
          Already identified from voice references: <strong className="font-medium text-fg">{referenceNames.join(", ")}</strong>
        </p>
      )}
      {labels.length === 0 ? (
        <Card className="p-6 text-sm text-fg-secondary">Every speaker is already named. Nothing to do here.</Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {labels.map((label, i) => {
            const clip = clips[i];
            const id = `clip-${label}`;
            const playing = player.playingId === id;
            const inputId = `${listId}-${i}`;
            return (
              <Card key={label} className={cx("flex flex-col p-5 transition-shadow", playing && "ring-2 ring-fg")}>
                <div className="flex items-center justify-between gap-2">
                  <Badge className={cx(colorFor(label), "text-sm")}>Speaker {label}</Badge>
                  <span className="text-xs text-fg-muted">{formatTalkTime(talk.get(label) ?? 0)} talk time</span>
                </div>
                {clip && (
                  <>
                    <blockquote className="mt-4 flex-1 border-l-2 border-line pl-3 text-sm leading-relaxed text-fg-secondary">
                      &ldquo;{clip.quote}&rdquo;
                    </blockquote>
                    <div className="mt-4 flex items-center gap-3">
                      <Button
                        variant={playing ? "primary" : "secondary"}
                        size="sm"
                        onClick={() => player.toggle(id, clip.start, clip.end)}
                        aria-label={`${playing ? "Stop" : "Play"} clip for speaker ${label}`}
                      >
                        <PlayIcon playing={playing} /> {playing ? "Stop" : "Play clip"}
                      </Button>
                      <span className="font-mono text-xs text-fg-muted">
                        [{formatTimestamp(clip.start)}] – [{formatTimestamp(clip.end)}]
                      </span>
                    </div>
                  </>
                )}
                <div className="mt-4 border-t border-line pt-4">
                  <label htmlFor={inputId} className="text-xs font-medium text-fg-secondary">
                    Who is speaker {label}?
                  </label>
                  <input
                    id={inputId}
                    list={listId}
                    value={names[label] ?? ""}
                    onChange={(e) => onNameChange(label, e.target.value)}
                    placeholder="Type a name"
                    autoComplete="off"
                    className={cx(inputClass, "mt-1.5")}
                  />
                  {suggestions.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5" aria-label="Suggested names">
                      {suggestions.map((name) => {
                        const active = names[label]?.trim() === name;
                        return (
                          <button
                            key={name}
                            type="button"
                            onClick={() => onNameChange(label, active ? "" : name)}
                            className={cx(
                              "rounded-full px-2.5 py-0.5 text-xs ring-1 ring-inset transition-colors",
                              active
                                ? "bg-primary text-primary-fg ring-primary"
                                : used.has(name)
                                  ? "text-fg-muted ring-line hover:text-fg-secondary"
                                  : "text-fg-secondary ring-line hover:bg-hover hover:text-fg",
                            )}
                          >
                            {name}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
      <datalist id={listId}>
        {suggestions.map((n) => (
          <option key={n} value={n} />
        ))}
      </datalist>
    </div>
  );
}
