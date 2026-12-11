import {
  AlignmentType,
  BorderStyle,
  Document,
  HeadingLevel,
  LevelFormat,
  Packer,
  Paragraph,
  ShadingType,
  Table,
  TableCell,
  TableRow,
  TextRun,
  WidthType,
  type ParagraphChild,
} from "docx";
import { parseMarkdown, splitTbc, type Block, type InlineRun } from "@/lib/markdown/parse";

const FONT = "Calibri";
const CODE_FONT = "Consolas";
const TBC_COLOR = "C00000";
const HEADER_FILL = "D9E2F3";
const NUMBERING_REF = "om-numbered";

const HEADINGS = [
  HeadingLevel.HEADING_1,
  HeadingLevel.HEADING_2,
  HeadingLevel.HEADING_3,
  HeadingLevel.HEADING_4,
  HeadingLevel.HEADING_5,
  HeadingLevel.HEADING_6,
] as const;

function textRuns(runs: InlineRun[], forceBold = false): ParagraphChild[] {
  const out: ParagraphChild[] = [];
  for (const run of runs) {
    for (const piece of splitTbc(run.text)) {
      out.push(
        new TextRun({
          text: piece.text,
          bold: forceBold || run.bold || piece.tbc,
          italics: run.italic,
          font: run.code ? CODE_FONT : undefined,
          color: piece.tbc ? TBC_COLOR : undefined,
        }),
      );
    }
  }
  return out;
}

const cellBorder = { style: BorderStyle.SINGLE, size: 4, color: "A6A6A6" };

function tableBlock(block: Extract<Block, { type: "table" }>): Table {
  const columns = block.header.length;
  const cell = (runs: InlineRun[], header: boolean) =>
    new TableCell({
      children: [new Paragraph({ children: textRuns(runs, header) })],
      shading: header ? { type: ShadingType.CLEAR, color: "auto", fill: HEADER_FILL } : undefined,
      margins: { top: 60, bottom: 60, left: 100, right: 100 },
      borders: { top: cellBorder, bottom: cellBorder, left: cellBorder, right: cellBorder },
    });
  return new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    rows: [
      new TableRow({ tableHeader: true, children: block.header.map((runs) => cell(runs, true)) }),
      ...block.rows.map(
        (row) => new TableRow({ children: Array.from({ length: columns }, (_, i) => cell(row[i] ?? [], false)) }),
      ),
    ],
  });
}

export function markdownToDocxChildren(markdown: string): (Paragraph | Table)[] {
  const children: (Paragraph | Table)[] = [];
  let listInstance = 0;
  for (const block of parseMarkdown(markdown)) {
    switch (block.type) {
      case "heading":
        children.push(new Paragraph({ heading: HEADINGS[block.level - 1], children: textRuns(block.runs) }));
        break;
      case "paragraph":
        children.push(new Paragraph({ children: textRuns(block.runs), spacing: { after: 120 } }));
        break;
      case "quote":
        children.push(new Paragraph({ children: textRuns(block.runs), indent: { left: 567 } }));
        break;
      case "list":
        listInstance += 1;
        for (const item of block.items) {
          const level = Math.min(item.level, 8);
          children.push(
            new Paragraph({
              children: textRuns(item.runs),
              ...(block.ordered
                ? { numbering: { reference: NUMBERING_REF, level, instance: listInstance } }
                : { bullet: { level } }),
            }),
          );
        }
        break;
      case "table":
        children.push(tableBlock(block), new Paragraph({ children: [] }));
        break;
      case "code":
        for (const line of block.lines) {
          children.push(new Paragraph({ children: [new TextRun({ text: line, font: CODE_FONT, size: 20 })] }));
        }
        break;
      case "rule":
        children.push(
          new Paragraph({ children: [], border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: "A6A6A6", space: 1 } } }),
        );
        break;
    }
  }
  return children;
}

export function buildMinutesDocument(markdown: string): Document {
  const heading = (size: number, color = "1F3864") => ({
    run: { font: FONT, size, bold: true, color },
    paragraph: { spacing: { before: 240, after: 120 } },
  });
  return new Document({
    creator: "open-minutes",
    styles: {
      default: {
        document: { run: { font: FONT, size: 22 } },
        heading1: heading(32),
        heading2: heading(26),
        heading3: heading(24, "2F5496"),
        heading4: heading(22, "2F5496"),
      },
    },
    numbering: {
      config: [
        {
          reference: NUMBERING_REF,
          levels: Array.from({ length: 9 }, (_, level) => ({
            level,
            format: LevelFormat.DECIMAL,
            text: `%${level + 1}.`,
            alignment: AlignmentType.START,
            style: { paragraph: { indent: { left: 720 * (level + 1), hanging: 360 } } },
          })),
        },
      ],
    },
    sections: [{ children: markdownToDocxChildren(markdown) }],
  });
}

export function minutesToDocxBlob(markdown: string): Promise<Blob> {
  return Packer.toBlob(buildMinutesDocument(markdown));
}

export function minutesToDocxBuffer(markdown: string): Promise<Buffer> {
  return Packer.toBuffer(buildMinutesDocument(markdown));
}
