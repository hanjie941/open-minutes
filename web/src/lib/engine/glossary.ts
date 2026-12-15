import { formatTimestamp } from "./time";
import type { Segment } from "./types";

export interface GlossaryRule {
  wrong: string[];
  right: string;
  caseSensitive: boolean;
  wholeWord: boolean;
}

export interface RepairEntry {
  segmentIndex: number;
  /** Segment start, in seconds. */
  timestamp: number;
  speaker: string;
  found: string;
  replacement: string;
  /** Surrounding text at the time of the replacement, for display only. */
  before: string;
  after: string;
}

export class GlossaryError extends Error {
  override name = "GlossaryError";
}

const CONTEXT_CHARS = 48;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Accepts `{"rules":[...]}` or a flat `{"wrong":"right"}` object; `$`-prefixed keys are comments. */
export function parseGlossary(input: unknown): GlossaryRule[] {
  let data = input;
  if (typeof input === "string") {
    if (!input.trim()) return [];
    try {
      data = JSON.parse(input);
    } catch (err) {
      throw new GlossaryError(`Glossary is not valid JSON: ${(err as Error).message}`);
    }
  }
  if (!isRecord(data)) throw new GlossaryError("Glossary must be a JSON object.");

  if ("rules" in data) {
    if (!Array.isArray(data.rules)) throw new GlossaryError('"rules" must be an array.');
    return data.rules.map((rule, i) => {
      const where = `rules[${i}]`;
      if (!isRecord(rule)) throw new GlossaryError(`${where} must be an object.`);
      const wrongRaw = rule.wrong;
      const wrong = typeof wrongRaw === "string" ? [wrongRaw] : wrongRaw;
      if (!Array.isArray(wrong) || wrong.length === 0 || !wrong.every((w) => typeof w === "string" && w.trim())) {
        throw new GlossaryError(`${where}.wrong must be a non-empty string or list of strings.`);
      }
      if (typeof rule.right !== "string") throw new GlossaryError(`${where}.right must be a string.`);
      if (rule.case_sensitive !== undefined && typeof rule.case_sensitive !== "boolean") {
        throw new GlossaryError(`${where}.case_sensitive must be true or false.`);
      }
      if (rule.whole_word !== undefined && typeof rule.whole_word !== "boolean") {
        throw new GlossaryError(`${where}.whole_word must be true or false.`);
      }
      return {
        wrong: wrong as string[],
        right: rule.right,
        caseSensitive: rule.case_sensitive ?? false,
        wholeWord: rule.whole_word ?? true,
      };
    });
  }

  const rules: GlossaryRule[] = [];
  for (const [wrong, right] of Object.entries(data)) {
    if (wrong.startsWith("$")) continue;
    if (typeof right !== "string") throw new GlossaryError(`Value for "${wrong}" must be a string.`);
    if (!wrong.trim()) throw new GlossaryError("Glossary keys must not be empty.");
    rules.push({ wrong: [wrong], right, caseSensitive: false, wholeWord: true });
  }
  return rules;
}

/** Authoritative spellings, unique, in rule order. */
export function glossaryTerms(rules: GlossaryRule[]): string[] {
  return [...new Set(rules.map((r) => r.right))];
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function buildPattern(wrong: string, caseSensitive: boolean, wholeWord: boolean): RegExp {
  let source = wrong.trim().split(/\s+/).map(escapeRegExp).join("\\s+");
  if (wholeWord) source = `(?<![\\p{L}\\p{N}_])${source}(?![\\p{L}\\p{N}_])`;
  return new RegExp(source, caseSensitive ? "gu" : "giu");
}

export function applyGlossary(
  segments: Segment[],
  rules: GlossaryRule[],
): { segments: Segment[]; entries: RepairEntry[] } {
  const pairs = rules
    .flatMap((r) => r.wrong.map((wrong) => ({ wrong, right: r.right, caseSensitive: r.caseSensitive, wholeWord: r.wholeWord })))
    .sort((a, b) => b.wrong.length - a.wrong.length)
    .map((p) => ({ ...p, pattern: buildPattern(p.wrong, p.caseSensitive, p.wholeWord) }));

  const entries: RepairEntry[] = [];
  const repaired = segments.map((seg, segmentIndex) => {
    let text = seg.text;
    for (const { right, pattern } of pairs) {
      text = text.replace(pattern, (found: string, offset: number, whole: string) => {
        if (found === right) return found;
        entries.push({
          segmentIndex,
          timestamp: seg.start,
          speaker: seg.speaker,
          found,
          replacement: right,
          before: whole.slice(Math.max(0, offset - CONTEXT_CHARS), offset),
          after: whole.slice(offset + found.length, offset + found.length + CONTEXT_CHARS),
        });
        return right;
      });
    }
    return text === seg.text ? seg : { ...seg, text };
  });
  return { segments: repaired, entries };
}

export function renderRepairLog(entries: RepairEntry[]): string {
  const groups = new Map<string, { found: string; replacement: string; count: number }>();
  for (const e of entries) {
    const key = JSON.stringify([e.found, e.replacement]);
    const group = groups.get(key);
    if (group) group.count += 1;
    else groups.set(key, { found: e.found, replacement: e.replacement, count: 1 });
  }
  const lines = [`Glossary repairs: ${entries.length} replacement(s) across ${groups.size} rule(s)`];
  if (entries.length) {
    lines.push("");
    for (const g of groups.values()) lines.push(`- "${g.found}" -> "${g.replacement}" x ${g.count}`);
    lines.push("");
    for (const e of entries) {
      lines.push(`[${formatTimestamp(e.timestamp)}] Speaker ${e.speaker}: "${e.found}" -> "${e.replacement}"`);
    }
  }
  return `${lines.join("\n")}\n`;
}
