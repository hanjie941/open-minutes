import { describe, expect, it } from "vitest";
import diarized from "@/demo/diarized.json";
import {
  applySpeakerMap,
  chooseClip,
  collapseRepeatedTokens,
  collapseWithStats,
  extractSegments,
  extractSegmentsWithStats,
  formatTimestamp,
  mergeSameSpeaker,
  planCuts,
  rebaseSegments,
  renderTranscriptForPrompt,
  suppressArtifactSpeakers,
  type Segment,
} from ".";

const seg = (speaker: string, start: number, end: number, text = "hello"): Segment => ({ speaker, start, end, text });

describe("collapseRepeatedTokens", () => {
  it("keeps at most three consecutive copies", () => {
    expect(collapseRepeatedTokens("um um um um um")).toBe("um um um");
  });
  it("compares case-insensitively and keeps the first spellings", () => {
    expect(collapseRepeatedTokens("Um um UM um so")).toBe("Um um UM so");
  });
  it("resets the run on a different word", () => {
    expect(collapseRepeatedTokens("a a a b a a a a")).toBe("a a a b a a a");
  });
  it("normalises whitespace", () => {
    expect(collapseRepeatedTokens("  hi\n\tthere  ")).toBe("hi there");
  });
  it("counts truncated loops", () => {
    expect(collapseWithStats("um um um um x y y y y y").loops).toBe(2);
    expect(collapseWithStats("um um um").loops).toBe(0);
  });
});

describe("extractSegments", () => {
  it("trims, collapses, drops empties and defaults the speaker", () => {
    const out = extractSegments({
      segments: [
        { speaker: "A", start: 0, end: 1, text: "  hi hi hi hi  " },
        { speaker: "B", start: 1, end: 2, text: "   " },
        { start: 2, end: 3, text: "who" },
      ],
    });
    expect(out).toEqual([
      { speaker: "A", start: 0, end: 1, text: "hi hi hi" },
      { speaker: "Unknown", start: 2, end: 3, text: "who" },
    ]);
  });
  it("tolerates junk input", () => {
    expect(extractSegments(null)).toEqual([]);
    expect(extractSegments({ segments: "nope" })).toEqual([]);
  });
});

describe("suppressArtifactSpeakers", () => {
  it("folds short unprotected labels into Unclear", () => {
    const { segments, folded } = suppressArtifactSpeakers(
      [seg("A", 0, 10), seg("D", 10, 11), seg("Ref", 11, 12), seg("D", 12, 13)],
      ["Ref"],
    );
    expect(folded).toBe(1);
    expect(segments.map((s) => s.speaker)).toEqual(["A", "Unclear", "Ref", "Unclear"]);
  });
  it("never counts Unclear itself as an artifact", () => {
    const { segments, folded } = suppressArtifactSpeakers([seg("A", 0, 10), seg("Unclear", 10, 11), seg("D", 11, 12)]);
    expect(folded).toBe(1);
    expect(segments.map((s) => s.speaker)).toEqual(["A", "Unclear", "Unclear"]);
  });
  it("uses total talk time across segments", () => {
    const { folded } = suppressArtifactSpeakers([seg("A", 0, 3), seg("A", 4, 6.5)]);
    expect(folded).toBe(0);
  });
});

describe("rebaseSegments", () => {
  it("is a no-op for a single chunk", () => {
    const input = [seg("A", 1, 2)];
    expect(rebaseSegments(input, { index: 1, total: 1, startOffset: 100 }, [])).toBe(input);
  });
  it("offsets times and part-qualifies unknown labels", () => {
    const out = rebaseSegments([seg("A", 1, 2), seg("Maya", 3, 4)], { index: 2, total: 3, startOffset: 600 }, ["Maya"]);
    expect(out).toEqual([seg("A (part 2)", 601, 602), seg("Maya", 603, 604)]);
  });
  it("never part-qualifies Unclear", () => {
    const out = rebaseSegments([seg("Unclear", 1, 2)], { index: 2, total: 2, startOffset: 10 }, []);
    expect(out).toEqual([seg("Unclear", 11, 12)]);
  });
});

describe("mergeSameSpeaker", () => {
  it("joins consecutive same-speaker segments within 3 s", () => {
    const out = mergeSameSpeaker([seg("A", 0, 1, "a"), seg("A", 4, 5, "b"), seg("A", 8.01, 9, "c"), seg("B", 9, 10, "d")]);
    expect(out).toEqual([seg("A", 0, 5, "a b"), seg("A", 8.01, 9, "c"), seg("B", 9, 10, "d")]);
  });
});

describe("applySpeakerMap", () => {
  it("renames exact labels and reports unmatched keys", () => {
    const { segments, unmatched } = applySpeakerMap([seg("A", 0, 1), seg("B", 1, 2)], { A: "Maya", Z: "Nobody" });
    expect(segments.map((s) => s.speaker)).toEqual(["Maya", "B"]);
    expect(unmatched).toEqual(["Z"]);
  });
});

describe("planCuts", () => {
  it("handles edge cases", () => {
    expect(planCuts(0, 600)).toEqual([]);
    expect(planCuts(500, 600)).toEqual([[0, 500]]);
    expect(planCuts(600, 600)).toEqual([[0, 600]]);
    expect(() => planCuts(10, 0)).toThrow();
  });
  it("splits into equal spans with the residue in the last", () => {
    const cuts = planCuts(1500, 600);
    expect(cuts).toHaveLength(3);
    expect(cuts[0]).toEqual([0, 500]);
    expect(cuts[1]).toEqual([500, 500]);
    expect(cuts[2]![0]).toBe(1000);
    expect(cuts[2]![0] + cuts[2]![1]).toBeCloseTo(1500, 9);
  });
  it("does not add a sliver chunk for float noise", () => {
    expect(planCuts(1200.0000000001, 600)).toHaveLength(2);
  });
});

describe("formatTimestamp", () => {
  it("rounds like Python and pads", () => {
    expect(formatTimestamp(0)).toBe("00:00:00");
    expect(formatTimestamp(63.57)).toBe("00:01:04");
    expect(formatTimestamp(3725.4)).toBe("01:02:05");
    expect(formatTimestamp(2.5)).toBe("00:00:02");
    expect(formatTimestamp(3.5)).toBe("00:00:04");
  });
});

describe("chooseClip", () => {
  it("takes the longest segment and caps at 8 s", () => {
    const clip = chooseClip([seg("A", 0, 2), seg("A", 10, 30, "long"), seg("B", 30, 31)], "A");
    expect(clip).toEqual({ label: "A", start: 10, end: 18, quote: "long" });
  });
  it("extends short clips up to the next different speaker, max 6 s", () => {
    expect(chooseClip([seg("A", 0, 2), seg("A", 2.5, 3), seg("B", 4, 9)], "A")).toMatchObject({ start: 0, end: 4 });
    expect(chooseClip([seg("A", 0, 2), seg("B", 9, 10)], "A")).toMatchObject({ end: 6 });
  });
  it("adds 1.5 s when nobody speaks afterwards, and never shrinks below the segment", () => {
    expect(chooseClip([seg("A", 0, 2)], "A")).toMatchObject({ end: 3.5 });
    expect(chooseClip([seg("A", 0, 5), seg("B", 5.2, 6)], "A")).toMatchObject({ end: 5.2 });
    expect(chooseClip([seg("A", 0, 5), seg("B", 4, 6)], "A")).toMatchObject({ end: 5 });
  });
  it("truncates long quotes", () => {
    const clip = chooseClip([seg("A", 0, 3, "x".repeat(300))], "A");
    expect(clip!.quote).toHaveLength(220);
    expect(clip!.quote.endsWith("…")).toBe(true);
    expect(chooseClip([seg("A", 0, 1)], "Z")).toBeNull();
  });
});

describe("renderTranscriptForPrompt", () => {
  it("renders header, text and blank line per segment", () => {
    expect(renderTranscriptForPrompt([seg("A", 0, 1.4, "Hi."), seg("B", 61, 62, "Yo.")])).toBe(
      "[00:00:00 - 00:00:01] Speaker A\nHi.\n\n[00:01:01 - 00:01:02] Speaker B\nYo.\n",
    );
  });
});

describe("demo fixture pipeline", () => {
  it("folds the phantom label, collapses the filler loop and merges", () => {
    const { segments, collapsedLoops } = extractSegmentsWithStats(diarized);
    expect(collapsedLoops).toBe(1);
    expect(segments.find((s) => s.text.includes("Um"))!.text).toContain("Agreed. Um um um Priya");
    const suppressed = suppressArtifactSpeakers(segments);
    expect(suppressed.folded).toBe(1);
    const merged = mergeSameSpeaker(suppressed.segments);
    expect(new Set(merged.map((s) => s.speaker))).toEqual(new Set(["A", "B", "C", "Unclear"]));
    expect(merged.length).toBeLessThan(segments.length);
  });
});
