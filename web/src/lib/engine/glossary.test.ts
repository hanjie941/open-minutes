import { describe, expect, it } from "vitest";
import demoGlossary from "@/demo/glossary.json";
import { applyGlossary, GlossaryError, glossaryTerms, parseGlossary, renderRepairLog, type Segment } from ".";

const seg = (text: string, start = 0, speaker = "A"): Segment => ({ speaker, start, end: start + 1, text });

describe("parseGlossary", () => {
  it("parses the rules shape with defaults", () => {
    const rules = parseGlossary(demoGlossary);
    expect(rules).toHaveLength(4);
    expect(rules[0]).toEqual({ wrong: ["fern leaf", "fernleaf", "fern-leaf"], right: "Fernleaf", caseSensitive: false, wholeWord: true });
    expect(rules[3]).toMatchObject({ wrong: ["Q A"], caseSensitive: true });
  });
  it("parses the flat shape and ignores $ keys", () => {
    expect(parseGlossary('{"$comment":"x","kube":"Kubernetes"}')).toEqual([
      { wrong: ["kube"], right: "Kubernetes", caseSensitive: false, wholeWord: true },
    ]);
  });
  it("rejects malformed input", () => {
    expect(() => parseGlossary("{")).toThrow(GlossaryError);
    expect(() => parseGlossary("[]")).toThrow(GlossaryError);
    expect(() => parseGlossary({ rules: [{ wrong: [], right: "x" }] })).toThrow(GlossaryError);
    expect(() => parseGlossary({ a: 1 })).toThrow(GlossaryError);
    expect(parseGlossary("  ")).toEqual([]);
  });
  it("lists unique authoritative terms", () => {
    expect(glossaryTerms(parseGlossary(demoGlossary))).toEqual(["Fernleaf", "Postgres", "A/B test", "QA"]);
  });
});

describe("applyGlossary", () => {
  it("prefers longer phrases and matches whitespace flexibly", () => {
    const rules = parseGlossary({ rules: [{ wrong: ["post", "post grass"], right: "Postgres" }] });
    const { segments, entries } = applyGlossary([seg("moving to post\n grass now")], rules);
    expect(segments[0]!.text).toBe("moving to Postgres now");
    expect(entries).toHaveLength(1);
    expect(entries[0]).toMatchObject({ found: "post\n grass", replacement: "Postgres", before: "moving to ", after: " now" });
  });
  it("respects whole-word with unicode lookarounds", () => {
    const rules = parseGlossary({ ab: "AB" });
    expect(applyGlossary([seg("tab ab ab_ éab ab.")], rules).segments[0]!.text).toBe("tab AB ab_ éab AB.");
  });
  it("supports whole_word false and case_sensitive", () => {
    const rules = parseGlossary({ rules: [{ wrong: "Q A", right: "QA", case_sensitive: true }, { wrong: "colour", right: "color", whole_word: false }] });
    const { segments } = applyGlossary([seg("q a Q A colours")], rules);
    expect(segments[0]!.text).toBe("q a QA colors");
  });
  it("does not log matches that are already correct", () => {
    const rules = parseGlossary({ rules: [{ wrong: ["fernleaf", "fern leaf"], right: "Fernleaf" }] });
    const { segments, entries } = applyGlossary([seg("Fernleaf and fern leaf", 12)], rules);
    expect(segments[0]!.text).toBe("Fernleaf and Fernleaf");
    expect(entries).toEqual([
      expect.objectContaining({ segmentIndex: 0, timestamp: 12, speaker: "A", found: "fern leaf", replacement: "Fernleaf" }),
    ]);
  });
  it("escapes regex metacharacters", () => {
    const { segments } = applyGlossary([seg("use c++ daily")], parseGlossary({ rules: [{ wrong: "c++", right: "C++", whole_word: false }] }));
    expect(segments[0]!.text).toBe("use C++ daily");
  });
});

describe("renderRepairLog", () => {
  it("summarises per rule then lists each entry", () => {
    const rules = parseGlossary(demoGlossary);
    const { entries } = applyGlossary(
      [seg("the fern leaf app", 1.6), seg("Q A signed off; fern leaf again", 10.1, "B"), seg("an a b test", 43.4, "B")],
      rules,
    );
    expect(renderRepairLog(entries)).toBe(
      [
        "Glossary repairs: 4 replacement(s) across 3 rule(s)",
        "",
        '- "fern leaf" -> "Fernleaf" x 2',
        '- "Q A" -> "QA" x 1',
        '- "a b test" -> "A/B test" x 1',
        "",
        '[00:00:02] Speaker A: "fern leaf" -> "Fernleaf"',
        '[00:00:10] Speaker B: "fern leaf" -> "Fernleaf"',
        '[00:00:10] Speaker B: "Q A" -> "QA"',
        '[00:00:43] Speaker B: "a b test" -> "A/B test"',
        "",
      ].join("\n"),
    );
  });
  it("handles no entries", () => {
    expect(renderRepairLog([])).toBe("Glossary repairs: 0 replacement(s) across 0 rule(s)\n");
  });
});
