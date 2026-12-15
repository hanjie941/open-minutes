"use client";

import type { Segment } from "@/lib/engine";
import type { ClipPlayer } from "@/lib/useClipPlayer";
import { Card, Stat, StepHeader } from "../ui";
import { TranscriptList } from "./TranscriptList";
import type { PipelineStats } from "./types";

const noun = (n: number, word: string) => (n === 1 ? word : `${word}s`);

export function TranscriptStep({
  segments,
  stats,
  speakers,
  player,
  colorFor,
}: {
  segments: Segment[];
  stats: PipelineStats;
  speakers: number;
  player: ClipPlayer;
  colorFor: (speaker: string) => string;
}) {
  return (
    <div>
      <StepHeader
        title="Clean transcript"
        description={
          <>
            The raw diarized output runs through the same engine as the CLI: filler loops are capped at three repeats, speaker
            labels with under 5 seconds of talk time are folded into <em>Unclear</em>, and consecutive lines from the same
            speaker are merged.
          </>
        }
      />
      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat value={`${stats.rawSegments} → ${segments.length}`} label="segments, raw → merged" />
        <Stat value={speakers} label="speakers detected" />
        <Stat
          value={stats.folded}
          label={`${noun(stats.folded, "phantom label")} folded into Unclear`}
          hint="Labels with under 5 s of total talk time are usually diarization artifacts."
        />
        <Stat
          value={stats.collapsedLoops}
          label={`${noun(stats.collapsedLoops, "filler loop")} collapsed`}
          hint="Runs of the same word are capped at three copies, a common transcription failure mode."
        />
      </div>
      <Card className="overflow-hidden">
        <TranscriptList segments={segments} player={player} colorFor={colorFor} idPrefix="transcript" />
      </Card>
    </div>
  );
}
