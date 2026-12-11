import type { Segment } from "@/lib/engine";

export interface PipelineStats {
  rawSegments: number;
  folded: number;
  collapsedLoops: number;
  parts: number;
}

export interface WorkspaceInput {
  mode: "demo" | "live";
  audioUrl: string;
  sourceName: string;
  title: string;
  duration: number;
  /** Segments after artifact folding and same-speaker merge, before naming. */
  segments: Segment[];
  stats: PipelineStats;
  referenceNames: string[];
  context: string;
  template: string;
  glossary: string;
  minutes?: string;
  initialNames?: Record<string, string>;
}
