import { describe, expect, it } from "vitest";
import { DEMO_MINUTES } from "@/demo/content.generated";
import { markdownToDocxChildren, minutesToDocxBuffer } from "./docx";

describe("docx export", () => {
  it("builds a valid .docx for the demo minutes", async () => {
    const buffer = await minutesToDocxBuffer(DEMO_MINUTES);
    expect(buffer.subarray(0, 2).toString()).toBe("PK");
    expect(buffer.length).toBeGreaterThan(5000);
  });

  it("maps blocks to paragraphs and tables", () => {
    const children = markdownToDocxChildren("# T\n\n- a\n\n| x |\n|---|\n| [TO BE CONFIRMED] |\n");
    expect(children.map((c) => c.constructor.name)).toEqual(["Paragraph", "Paragraph", "Table", "Paragraph"]);
  });
});
