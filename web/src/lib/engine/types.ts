export interface Segment {
  speaker: string;
  /** Seconds from the start of the recording. */
  start: number;
  end: number;
  text: string;
}

export interface ChunkInfo {
  /** 1-based part number. */
  index: number;
  total: number;
  startOffset: number;
}

/** [start, length] in seconds. */
export type Cut = [number, number];

export interface Clip {
  label: string;
  start: number;
  end: number;
  quote: string;
}

export const UNCLEAR = "Unclear";
export const UNKNOWN = "Unknown";
