import { describe, expect, it } from "vitest";
import { DEMO_MINUTES } from "@/demo/content.generated";
import { parseInline, parseMarkdown, splitTableRow, splitTbc, stripMarkdownFence } from "./parse";

describe("parseInline", () => {
  it("handles bold, italic, code and plain text", () => {
    expect(parseInline("a **b** *c* `d` e")).toEqual([
      { text: "a " },
      { text: "b", bold: true },
      { text: " " },
      { text: "c", italic: true },
      { text: " " },
      { text: "d", code: true },
      { text: " e" },
    ]);
  });
  it("nests italic inside bold and keeps link text", () => {
    expect(parseInline("**x *y* z** [site](https://example.com)")).toEqual([
      { text: "x ", bold: true },
      { text: "y", bold: true, italic: true },
      { text: " z", bold: true },
      { text: " site" },
    ]);
  });
  it("keeps bracketed markers and snake_case untouched", () => {
    expect(parseInline("[TO BE CONFIRMED] at [00:00:10] my_var_name")).toEqual([
      { text: "[TO BE CONFIRMED] at [00:00:10] my_var_name" },
    ]);
  });
  it("treats inferred markers as italic and honours escapes", () => {
    expect(parseInline("Maya *(inferred)* \\*literal\\*")).toEqual([
      { text: "Maya " },
      { text: "(inferred)", italic: true },
      { text: " *literal*" },
    ]);
  });
});

describe("parseMarkdown", () => {
  it("parses headings, paragraphs, lists, tables, rules and code", () => {
    const blocks = parseMarkdown(
      [
        "# Title",
        "",
        "Line one",
        "line two.",
        "",
        "- a",
        "  - nested",
        "- b",
        "",
        "1. first",
        "2. second",
        "",
        "| # | Owner |",
        "|---|:-----:|",
        "| 1 | [TO BE CONFIRMED] |",
        "| 2 |",
        "",
        "---",
        "```",
        "code here",
        "```",
        "> quoted",
      ].join("\n"),
    );
    expect(blocks.map((b) => b.type)).toEqual(["heading", "paragraph", "list", "list", "table", "rule", "code", "quote"]);
    expect(blocks[1]).toEqual({ type: "paragraph", runs: [{ text: "Line one line two." }] });
    expect(blocks[2]).toEqual({
      type: "list",
      ordered: false,
      items: [
        { level: 0, runs: [{ text: "a" }] },
        { level: 1, runs: [{ text: "nested" }] },
        { level: 0, runs: [{ text: "b" }] },
      ],
    });
    expect(blocks[3]).toMatchObject({ type: "list", ordered: true });
    expect(blocks[4]).toEqual({
      type: "table",
      header: [[{ text: "#" }], [{ text: "Owner" }]],
      rows: [
        [[{ text: "1" }], [{ text: "[TO BE CONFIRMED]" }]],
        [[{ text: "2" }], []],
      ],
    });
    expect(blocks[6]).toEqual({ type: "code", lines: ["code here"] });
  });

  it("parses the demo minutes into the expected structure", () => {
    const blocks = parseMarkdown(DEMO_MINUTES);
    expect(blocks[0]).toMatchObject({ type: "heading", level: 1 });
    expect(blocks.filter((b) => b.type === "table")).toHaveLength(3);
    expect(blocks.filter((b) => b.type === "heading" && b.level === 3)).toHaveLength(3);
  });
});

describe("helpers", () => {
  it("splits table rows with escaped pipes", () => {
    expect(splitTableRow("| a | b \\| c |")).toEqual(["a", "b | c"]);
  });
  it("strips a wrapping markdown fence only", () => {
    expect(stripMarkdownFence("```markdown\n# Hi\n```\n")).toBe("# Hi");
    expect(stripMarkdownFence("```\n# Hi\n```")).toBe("# Hi");
    expect(stripMarkdownFence("# Hi\n\n```\nx\n```")).toBe("# Hi\n\n```\nx\n```");
  });
  it("isolates TBC markers", () => {
    expect(splitTbc("Owner: [TO BE CONFIRMED].")).toEqual([
      { text: "Owner: ", tbc: false },
      { text: "[TO BE CONFIRMED]", tbc: true },
      { text: ".", tbc: false },
    ]);
  });
});
