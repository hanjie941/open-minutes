import { extractSegmentsWithStats, mergeSameSpeaker, suppressArtifactSpeakers } from "@/lib/engine";
import type { WorkspaceInput } from "@/components/workspace/types";
import { DEMO_CONTEXT, DEMO_GLOSSARY_JSON, DEMO_MINUTES, DEMO_TEMPLATE } from "./content.generated";
import diarized from "./diarized.json";

/** The bundled fictional "Fernleaf" sync, run through the real engine exactly as a live upload would be. */
export function buildDemoInput(): WorkspaceInput {
  const { segments: raw, collapsedLoops } = extractSegmentsWithStats(diarized);
  const { segments, folded } = suppressArtifactSpeakers(raw);
  return {
    mode: "demo",
    audioUrl: "/demo/demo-meeting.m4a",
    sourceName: "demo-meeting.m4a",
    title: "Fernleaf Product Sync",
    duration: diarized.duration,
    segments: mergeSameSpeaker(segments),
    stats: { rawSegments: raw.length, folded, collapsedLoops, parts: 1 },
    referenceNames: [],
    context: DEMO_CONTEXT,
    template: DEMO_TEMPLATE,
    glossary: DEMO_GLOSSARY_JSON,
    minutes: DEMO_MINUTES,
  };
}
