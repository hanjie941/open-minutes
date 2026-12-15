"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useKeys } from "@/lib/keys";
import { generateMinutes, MINUTES_PROVIDERS, type MinutesProvider } from "@/lib/providers/minutes";
import { KeysPanel } from "../KeysPanel";
import { MinutesView } from "../MinutesView";
import { Badge, Button, Card, cx, DownloadIcon, Field, inputClass, Spinner, StepHeader, textareaClass } from "../ui";

export interface MinutesState {
  markdown: string;
  origin: "sample" | "live";
  label: string;
  /** User message the minutes were generated from; null for the bundled sample. */
  basis: string | null;
}

export interface ExportActions {
  markdown: () => void;
  docx: () => Promise<void>;
  transcript: () => void;
  repairLog: () => void;
  speakerMap: () => void;
}

export function MinutesStep({
  mode,
  minutes,
  onMinutes,
  systemPrompt,
  userMessage,
  title,
  onTitle,
  context,
  onContext,
  template,
  onTemplate,
  exports,
}: {
  mode: "demo" | "live";
  minutes: MinutesState | null;
  onMinutes: (m: MinutesState) => void;
  systemPrompt: string;
  userMessage: string;
  title: string;
  onTitle: (v: string) => void;
  context: string;
  onContext: (v: string) => void;
  template: string;
  onTemplate: (v: string) => void;
  exports: ExportActions;
}) {
  const id = useId();
  const { keys } = useKeys();
  const [provider, setProvider] = useState<MinutesProvider>("openai");
  const [models, setModels] = useState<Record<MinutesProvider, string>>(
    () => Object.fromEntries(MINUTES_PROVIDERS.map((p) => [p.id, p.defaultModel])) as Record<MinutesProvider, string>,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [docxBusy, setDocxBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const userPicked = useRef(false);

  useEffect(() => {
    if (userPicked.current || keys[provider]) return;
    const withKey = MINUTES_PROVIDERS.find((p) => keys[p.id]);
    if (withKey) setProvider(withKey.id);
  }, [keys, provider]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const key = keys[provider];
  const providerLabel = MINUTES_PROVIDERS.find((p) => p.id === provider)!.label;
  const stale = minutes?.basis != null && minutes.basis !== userMessage;

  async function run() {
    if (!key) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError(null);
    try {
      const model = models[provider].trim();
      const markdown = await generateMinutes({
        provider,
        apiKey: key,
        model,
        system: systemPrompt,
        user: userMessage,
        signal: controller.signal,
      });
      onMinutes({ markdown, origin: "live", label: `${providerLabel} · ${model}`, basis: userMessage });
    } catch (err) {
      if ((err as Error).name !== "AbortError") setError((err as Error).message);
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setBusy(false);
      }
    }
  }

  async function downloadDocx() {
    setDocxBusy(true);
    try {
      await exports.docx();
    } finally {
      setDocxBusy(false);
    }
  }

  const generateLabel = mode === "demo" ? "Regenerate live with my key" : minutes ? "Regenerate minutes" : "Generate minutes";

  return (
    <div>
      <StepHeader
        title="Minutes"
        description={
          mode === "demo"
            ? "The sample minutes below were generated from this exact transcript by the CLI. Add your own key to regenerate them live in your browser, or tweak the context and template first."
            : "Generate structured minutes from the named, glossary-corrected transcript. Unknown facts are marked [TO BE CONFIRMED] rather than invented."
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-1">
          <Card className="space-y-4 p-5">
            <h3 className="text-sm font-semibold text-fg">Model</h3>
            <div className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1" role="radiogroup" aria-label="Minutes provider">
              {MINUTES_PROVIDERS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  role="radio"
                  aria-checked={provider === p.id}
                  onClick={() => {
                    userPicked.current = true;
                    setProvider(p.id);
                  }}
                  className={cx(
                    "rounded-md px-2 py-1.5 text-xs font-medium transition-colors",
                    provider === p.id ? "bg-surface text-fg shadow-sm" : "text-fg-secondary hover:text-fg",
                  )}
                >
                  {p.label.replace("Google ", "")}
                </button>
              ))}
            </div>
            <Field label="Model name" htmlFor={`${id}-model`}>
              <input
                id={`${id}-model`}
                value={models[provider]}
                onChange={(e) => setModels((m) => ({ ...m, [provider]: e.target.value }))}
                className={cx(inputClass, "font-mono")}
                spellCheck={false}
              />
            </Field>
            {key ? (
              <Button variant="primary" className="w-full" onClick={run} disabled={busy || !models[provider].trim()}>
                {busy ? (
                  <>
                    <Spinner /> Writing minutes…
                  </>
                ) : (
                  generateLabel
                )}
              </Button>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-fg-secondary">Add a {providerLabel} key to {mode === "demo" ? "regenerate live" : "generate"}.</p>
                <KeysPanel only={[provider]} compact />
              </div>
            )}
            {busy && (
              <Button variant="ghost" size="sm" className="w-full" onClick={() => abortRef.current?.abort()}>
                Cancel
              </Button>
            )}
            {error && (
              <p className="rounded-lg bg-danger-bg p-3 text-xs text-danger ring-1 ring-danger/30" role="alert">
                {error}
              </p>
            )}
          </Card>

          <Card className="p-5">
            <h3 className="text-sm font-semibold text-fg">Inputs</h3>
            <div className="mt-4 space-y-4">
              <Field label="Meeting title" htmlFor={`${id}-title`} hint="Fills {{title}} in the template.">
                <input id={`${id}-title`} value={title} onChange={(e) => onTitle(e.target.value)} className={inputClass} />
              </Field>
              <Field label="Context" htmlFor={`${id}-context`} hint="Who attends, roles, terminology. A Markdown table with a Name column feeds the speaker suggestions.">
                <textarea
                  id={`${id}-context`}
                  value={context}
                  onChange={(e) => onContext(e.target.value)}
                  rows={6}
                  className={textareaClass}
                  spellCheck={false}
                />
              </Field>
              <Field label="Template" htmlFor={`${id}-template`} hint="Markdown layout the minutes must follow.">
                <textarea
                  id={`${id}-template`}
                  value={template}
                  onChange={(e) => onTemplate(e.target.value)}
                  rows={6}
                  className={textareaClass}
                  spellCheck={false}
                />
              </Field>
              <details className="group text-sm">
                <summary className="cursor-pointer text-xs font-medium text-fg-secondary underline decoration-line underline-offset-2 hover:text-fg hover:decoration-fg">
                  View the exact prompt sent to the model
                </summary>
                <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-zinc-900 p-3 font-mono ring-1 ring-line dark:bg-zinc-950 text-[11px] leading-relaxed whitespace-pre-wrap text-zinc-100">
                  {`--- system ---\n${systemPrompt}\n--- user ---\n${userMessage}`}
                </pre>
              </details>
            </div>
          </Card>
        </div>

        <div className="lg:col-span-2">
          <Card className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-subtle px-5 py-3">
              <div className="flex items-center gap-2">
                {minutes ? (
                  <Badge
                    className={
                      minutes.origin === "sample"
                        ? "bg-muted text-fg-secondary ring-line"
                        : "bg-primary text-primary-fg ring-primary"
                    }
                  >
                    {minutes.label}
                  </Badge>
                ) : (
                  <span className="text-xs text-fg-muted">No minutes yet</span>
                )}
                {stale && <span className="text-xs text-amber-700 dark:text-amber-400">Inputs changed since generation</span>}
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button size="sm" onClick={exports.markdown} disabled={!minutes}>
                  <DownloadIcon /> .md
                </Button>
                <Button size="sm" onClick={downloadDocx} disabled={!minutes || docxBusy}>
                  {docxBusy ? <Spinner /> : <DownloadIcon />} .docx
                </Button>
                <Button size="sm" onClick={exports.transcript}>
                  <DownloadIcon /> Transcript
                </Button>
                <Button size="sm" onClick={exports.repairLog}>
                  <DownloadIcon /> Repair log
                </Button>
                <Button size="sm" onClick={exports.speakerMap}>
                  <DownloadIcon /> Speaker map
                </Button>
              </div>
            </div>
            <div className={cx("px-5 py-6 sm:px-8", busy && "opacity-50")}>
              {minutes ? (
                <MinutesView markdown={minutes.markdown} />
              ) : (
                <div className="py-16 text-center text-sm text-fg-muted">
                  {busy ? "Writing minutes…" : "Choose a model and generate to see the minutes here."}
                </div>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
