import { describe, expect, it } from "vitest";
import { DEMO_CONTEXT } from "@/demo/content.generated";
import { buildUserMessage, namesFromContext } from "./prompts";

describe("buildUserMessage", () => {
  it("matches the CLI layout", () => {
    const msg = buildUserMessage({
      template: "# {{title}}\n{{source}} / {{duration}}\n",
      title: "Sync",
      source: "a.m4a",
      duration: "00:01:04",
      context: "",
      glossaryTerms: ["Fernleaf", "QA"],
      segments: [{ speaker: "Maya", start: 0, end: 1, text: "Hi." }],
    });
    expect(msg).toBe(
      [
        "# Template",
        "",
        "# Sync\na.m4a / 00:01:04",
        "",
        "# Context",
        "",
        "(none provided)",
        "",
        "# Glossary (authoritative spellings)",
        "",
        "- Fernleaf\n- QA",
        "",
        "# Transcript",
        "",
        "[00:00:00 - 00:00:01] Speaker Maya\nHi.\n",
      ].join("\n"),
    );
  });
});

describe("namesFromContext", () => {
  it("reads the cast table", () => {
    expect(namesFromContext(DEMO_CONTEXT)).toEqual(["Maya", "Daniel", "Priya"]);
  });
});
