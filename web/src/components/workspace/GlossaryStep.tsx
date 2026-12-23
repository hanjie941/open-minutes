"use client";

import { useId, useMemo } from "react";
import { formatTimestamp, type RepairEntry } from "@/lib/engine";
import { Badge, Button, Card, cx, DownloadIcon, StepHeader, textareaClass } from "../ui";

export function GlossaryStep({
  glossary,
  onGlossaryChange,
  error,
  terms,
  entries,
  colorFor,
  onDownloadLog,
  onReset,
}: {
  glossary: string;
  onGlossaryChange: (value: string) => void;
  error: string | null;
  terms: string[];
  entries: RepairEntry[];
  colorFor: (speaker: string) => string;
  onDownloadLog: () => void;
  onReset?: () => void;
}) {
  const id = useId();
  const summary = useMemo(() => {
    const groups = new Map<string, { found: string; replacement: string; count: number }>();
    for (const e of entries) {
      const key = `${e.found}\u0000${e.replacement}`;
      const g = groups.get(key);
      if (g) g.count++;
      else groups.set(key, { found: e.found, replacement: e.replacement, count: 1 });
    }
    return [...groups.values()];
  }, [entries]);

  return (
    <div>
      <StepHeader
        title="Repair terminology"
        description="Speech-to-text reliably mangles product names and jargon. A glossary of known mistakes fixes them deterministically before the transcript reaches the model, and every change is logged so nothing is silently rewritten."
        actions={
          <Button onClick={onDownloadLog}>
            <DownloadIcon /> Repair log (.txt)
          </Button>
        }
      />
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <div className="flex items-center justify-between">
            <label htmlFor={id} className="text-sm font-medium text-fg">
              Glossary JSON
            </label>
            {onReset && (
              <button type="button" onClick={onReset} className="text-xs text-fg-muted hover:text-fg">
                Reset
              </button>
            )}
          </div>
          <textarea
            id={id}
            value={glossary}
            onChange={(e) => onGlossaryChange(e.target.value)}
            spellCheck={false}
            rows={16}
            aria-invalid={!!error}
            aria-describedby={`${id}-status`}
            className={cx(textareaClass, "mt-1.5 min-h-72", error && "ring-danger focus:ring-danger")}
          />
          <p id={`${id}-status`} className={cx("mt-2 text-xs", error ? "text-danger" : "text-fg-muted")} role="status">
            {error ?? (
              <>
                Valid. Shapes: <code className="font-mono">{'{"rules":[{"wrong":[...],"right":"..."}]}'}</code> or a flat{" "}
                <code className="font-mono">{'{"wrong":"right"}'}</code> map. Matching is case-insensitive and whole-word by
                default; keys starting with <code className="font-mono">$</code> are comments.
              </>
            )}
          </p>
          {terms.length > 0 && (
            <div className="mt-4">
              <div className="text-xs font-medium text-fg-secondary">Authoritative spellings sent to the model</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {terms.map((t) => (
                  <Badge key={t} className="bg-page text-fg-secondary ring-line">
                    {t}
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-3">
          <div className="flex items-baseline justify-between">
            <h3 className="text-sm font-medium text-fg">Live repair log</h3>
            <span className="text-xs text-fg-muted" aria-live="polite">
              {entries.length} replacement{entries.length === 1 ? "" : "s"} across {summary.length} rule
              {summary.length === 1 ? "" : "s"}
            </span>
          </div>
          {summary.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {summary.map((g) => (
                <span
                  key={`${g.found}-${g.replacement}`}
                  className="inline-flex items-center gap-1.5 rounded-md bg-surface px-2 py-1 text-xs ring-1 ring-line"
                >
                  <del className="text-red-600 dark:text-red-400">{g.found}</del>
                  <span className="text-fg-muted" aria-hidden="true">→</span>
                  <ins className="font-medium text-emerald-700 no-underline dark:text-emerald-400">{g.replacement}</ins>
                  <span className="text-fg-muted">×{g.count}</span>
                </span>
              ))}
            </div>
          )}
          <Card className="mt-3 overflow-hidden">
            {entries.length === 0 ? (
              <p className="p-6 text-sm text-fg-muted">
                {error ? "Fix the glossary JSON to see repairs." : "No replacements. The transcript already matches the glossary."}
              </p>
            ) : (
              <ol className="max-h-[32rem] divide-y divide-line overflow-y-auto">
                {entries.map((e, i) => (
                  <li key={i} className="px-4 py-3 text-sm">
                    <div className="mb-1 flex items-center gap-2">
                      <span className="font-mono text-xs text-fg-muted">[{formatTimestamp(e.timestamp)}]</span>
                      <Badge className={colorFor(e.speaker)}>{e.speaker}</Badge>
                    </div>
                    <p className="leading-relaxed text-fg-secondary">
                      {e.before.length >= 48 && "…"}
                      {e.before}
                      <del className="rounded bg-red-50 px-0.5 text-red-700 dark:bg-red-500/15 dark:text-red-300">{e.found}</del>
                      <ins className="ml-0.5 rounded bg-emerald-50 px-0.5 font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300 no-underline">
                        {e.replacement}
                      </ins>
                      {e.after}
                      {e.after.length >= 48 && "…"}
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
