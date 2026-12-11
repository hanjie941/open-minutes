import { renderTranscriptForPrompt, type Segment } from "@/lib/engine";
import { DEFAULT_TEMPLATE, MINUTES_SYSTEM_PROMPT } from "@/lib/resources.generated";

export { DEFAULT_TEMPLATE, MINUTES_SYSTEM_PROMPT };

export interface TemplateVars {
  title: string;
  source: string;
  duration: string;
}

export function fillTemplate(template: string, vars: TemplateVars): string {
  return template
    .replaceAll("{{title}}", vars.title)
    .replaceAll("{{source}}", vars.source)
    .replaceAll("{{duration}}", vars.duration);
}

export interface UserMessageInput extends TemplateVars {
  template: string;
  context: string;
  glossaryTerms: string[];
  segments: Segment[];
}

export function buildUserMessage(input: UserMessageInput): string {
  const glossary = input.glossaryTerms.length ? input.glossaryTerms.map((t) => `- ${t}`).join("\n") : "(none provided)";
  return [
    "# Template",
    "",
    fillTemplate(input.template, input).trim(),
    "",
    "# Context",
    "",
    input.context.trim() || "(none provided)",
    "",
    "# Glossary (authoritative spellings)",
    "",
    glossary,
    "",
    "# Transcript",
    "",
    renderTranscriptForPrompt(input.segments),
  ].join("\n");
}

/** Names from the first column of any Markdown table whose header is "Name". */
export function namesFromContext(context: string): string[] {
  const names: string[] = [];
  const lines = context.split(/\r?\n/);
  for (let i = 0; i < lines.length - 1; i++) {
    const header = lines[i]!.trim();
    if (!header.startsWith("|") || !/^\|?\s*:?-+/.test(lines[i + 1]!.trim())) continue;
    const cells = header.replace(/^\||\|$/g, "").split("|").map((c) => c.trim().toLowerCase());
    const col = cells.findIndex((c) => c === "name" || c === "names" || c === "person");
    if (col < 0) continue;
    for (let j = i + 2; j < lines.length && lines[j]!.trim().startsWith("|"); j++) {
      const value = lines[j]!.trim().replace(/^\||\|$/g, "").split("|")[col]?.replace(/[*_`]/g, "").trim();
      if (value && !names.includes(value)) names.push(value);
    }
  }
  return names;
}
