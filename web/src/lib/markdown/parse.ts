export interface InlineRun {
  text: string;
  bold?: boolean;
  italic?: boolean;
  code?: boolean;
}

export interface ListItem {
  level: number;
  runs: InlineRun[];
}

export type Block =
  | { type: "heading"; level: number; runs: InlineRun[] }
  | { type: "paragraph"; runs: InlineRun[] }
  | { type: "list"; ordered: boolean; items: ListItem[] }
  | { type: "table"; header: InlineRun[][]; rows: InlineRun[][][] }
  | { type: "code"; lines: string[] }
  | { type: "quote"; runs: InlineRun[] }
  | { type: "rule" };

type Marks = Pick<InlineRun, "bold" | "italic">;

const INLINE_PATTERNS: { kind: "code" | "bold" | "italic" | "link"; re: RegExp }[] = [
  { kind: "code", re: /`([^`]+)`/ },
  { kind: "bold", re: /\*\*(.+?)\*\*|__(.+?)__/ },
  { kind: "italic", re: /\*(?![\s*])(.+?)(?<![\s\\])\*|(?<![\p{L}\p{N}_])_(?![\s_])(.+?)(?<!\s)_(?![\p{L}\p{N}_])/u },
  { kind: "link", re: /\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/ },
];

function unescape(text: string): string {
  return text.replace(/\\([\\`*_{}[\]()#+\-.!|>~])/g, "$1");
}

function pushText(out: InlineRun[], text: string, marks: Marks) {
  if (!text) return;
  const last = out[out.length - 1];
  if (last && !last.code && !!last.bold === !!marks.bold && !!last.italic === !!marks.italic) {
    last.text += text;
  } else {
    out.push({ text, ...(marks.bold && { bold: true }), ...(marks.italic && { italic: true }) });
  }
}

export function parseInline(text: string, marks: Marks = {}): InlineRun[] {
  const out: InlineRun[] = [];
  let rest = text;
  while (rest) {
    let best: { kind: (typeof INLINE_PATTERNS)[number]["kind"]; match: RegExpExecArray } | null = null;
    for (const { kind, re } of INLINE_PATTERNS) {
      const match = re.exec(rest);
      if (match && isUnescaped(rest, match.index) && (!best || match.index < best.match.index)) best = { kind, match };
    }
    if (!best) {
      pushText(out, unescape(rest), marks);
      break;
    }
    const { kind, match } = best;
    pushText(out, unescape(rest.slice(0, match.index)), marks);
    const inner = match[1] ?? match[2] ?? "";
    if (kind === "code") out.push({ text: inner, code: true, ...(marks.bold && { bold: true }), ...(marks.italic && { italic: true }) });
    else if (kind === "bold") for (const r of parseInline(inner, { ...marks, bold: true })) appendRun(out, r);
    else if (kind === "italic") for (const r of parseInline(inner, { ...marks, italic: true })) appendRun(out, r);
    else for (const r of parseInline(inner, marks)) appendRun(out, r);
    rest = rest.slice(match.index + match[0].length);
  }
  return out;
}

function isUnescaped(text: string, index: number): boolean {
  let slashes = 0;
  for (let i = index - 1; i >= 0 && text[i] === "\\"; i--) slashes++;
  return slashes % 2 === 0;
}

function appendRun(out: InlineRun[], run: InlineRun) {
  if (run.code) out.push(run);
  else pushText(out, run.text, run);
}

const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const LIST_ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;
const FENCE = /^\s*(```|~~~)/;
const TABLE_SEPARATOR = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

export function splitTableRow(line: string): string[] {
  let row = line.trim();
  if (row.startsWith("|")) row = row.slice(1);
  if (row.endsWith("|") && !row.endsWith("\\|")) row = row.slice(0, -1);
  const cells: string[] = [];
  let current = "";
  for (let i = 0; i < row.length; i++) {
    const ch = row[i];
    if (ch === "\\" && row[i + 1] === "|") {
      current += "|";
      i++;
    } else if (ch === "|") {
      cells.push(current.trim());
      current = "";
    } else {
      current += ch;
    }
  }
  cells.push(current.trim());
  return cells;
}

function isTableStart(lines: string[], i: number): boolean {
  const line = lines[i] ?? "";
  const next = lines[i + 1] ?? "";
  return line.includes("|") && next.includes("-") && TABLE_SEPARATOR.test(next);
}

/** Parses the Markdown subset that meeting minutes use into flat blocks. */
export function parseMarkdown(markdown: string): Block[] {
  const lines = markdown.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i]!;
    if (!line.trim()) {
      i++;
      continue;
    }

    if (FENCE.test(line)) {
      const fence = line.trim().slice(0, 3);
      const code: string[] = [];
      i++;
      while (i < lines.length && !lines[i]!.trim().startsWith(fence)) code.push(lines[i++]!);
      i++;
      blocks.push({ type: "code", lines: code });
      continue;
    }

    const heading = HEADING.exec(line);
    if (heading) {
      blocks.push({ type: "heading", level: heading[1]!.length, runs: parseInline(heading[2]!) });
      i++;
      continue;
    }

    if (isTableStart(lines, i)) {
      const header = splitTableRow(line).map((c) => parseInline(c));
      const rows: InlineRun[][][] = [];
      i += 2;
      while (i < lines.length && lines[i]!.trim() && lines[i]!.includes("|")) {
        const cells = splitTableRow(lines[i]!).map((c) => parseInline(c));
        while (cells.length < header.length) cells.push([]);
        rows.push(cells.slice(0, header.length));
        i++;
      }
      blocks.push({ type: "table", header, rows });
      continue;
    }

    if (RULE.test(line)) {
      blocks.push({ type: "rule" });
      i++;
      continue;
    }

    const first = LIST_ITEM.exec(line);
    if (first) {
      const ordered = /\d/.test(first[2]!);
      const items: ListItem[] = [];
      while (i < lines.length) {
        const m = LIST_ITEM.exec(lines[i]!);
        if (m) {
          items.push({ level: Math.floor(m[1]!.replace(/\t/g, "    ").length / 2), runs: parseInline(m[3]!) });
          i++;
        } else if (lines[i]!.trim() && /^\s+/.test(lines[i]!) && items.length) {
          const last = items[items.length - 1]!;
          last.runs = [...last.runs, ...parseInline(` ${lines[i]!.trim()}`)];
          i++;
        } else {
          break;
        }
      }
      blocks.push({ type: "list", ordered, items });
      continue;
    }

    if (/^\s*>/.test(line)) {
      const quote: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i]!)) quote.push(lines[i++]!.replace(/^\s*>\s?/, ""));
      blocks.push({ type: "quote", runs: parseInline(quote.join(" ").trim()) });
      continue;
    }

    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i]!.trim() &&
      !HEADING.test(lines[i]!) &&
      !FENCE.test(lines[i]!) &&
      !LIST_ITEM.test(lines[i]!) &&
      !isTableStart(lines, i) &&
      !/^\s*>/.test(lines[i]!)
    ) {
      para.push(lines[i++]!.trim());
    }
    blocks.push({ type: "paragraph", runs: parseInline(para.join(" ")) });
  }
  return blocks;
}

/** Removes a single ```markdown (or bare ```) fence wrapping the whole document. */
export function stripMarkdownFence(text: string): string {
  const match = /^\s*```(?:markdown|md)?[ \t]*\n([\s\S]*?)\n```\s*$/i.exec(text);
  return match ? match[1]! : text.trim();
}

export const TBC_MARKER = "[TO BE CONFIRMED]";

/** Splits text so every `[TO BE CONFIRMED]` is its own piece. */
export function splitTbc(text: string): { text: string; tbc: boolean }[] {
  return text
    .split(/(\[TO BE CONFIRMED\])/)
    .filter(Boolean)
    .map((piece) => ({ text: piece, tbc: piece === TBC_MARKER }));
}
