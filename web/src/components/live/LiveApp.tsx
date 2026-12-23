"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { probeDuration } from "@/lib/audio/process";
import { formatTimestamp, mergeSameSpeaker } from "@/lib/engine";
import { useKeys } from "@/lib/keys";
import { DEFAULT_TEMPLATE } from "@/lib/prompts";
import {
  planTranscription,
  transcribe,
  TRANSCRIBE_DEFAULT_MODELS,
  type PartProgress,
  type ReferenceClip,
  type TranscribeProvider,
} from "@/lib/providers/transcribe";
import { KeysPanel } from "../KeysPanel";
import { Button, Card, cx, Field, inputClass, Spinner } from "../ui";
import { Workspace } from "../workspace/Workspace";
import type { WorkspaceInput } from "../workspace/types";
import { ReferenceClips } from "./ReferenceClips";

const EMPTY_GLOSSARY = `{
  "$comment": "Map misheard words to the correct spelling. Example: { \\"wrong\\": [\\"post grass\\"], \\"right\\": \\"Postgres\\" }",
  "rules": []
}
`;

const PROVIDER_LABELS: Record<TranscribeProvider, string> = { openai: "OpenAI", gemini: "Google Gemini" };

function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(0)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function formatCost(usd: number): string {
  return usd < 0.01 ? "$0.01" : `$${usd.toFixed(2)}`;
}

function SectionCard({ n, title, children, done }: { n: number; title: string; children: React.ReactNode; done?: boolean }) {
  return (
    <Card className="p-5 sm:p-6">
      <h2 className="flex items-center gap-3 text-base font-semibold text-fg">
        <span
          className={cx(
            "grid size-6 place-items-center rounded-full text-xs font-semibold",
            done ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400" : "bg-primary text-primary-fg",
          )}
        >
          {done ? "✓" : n}
        </span>
        {title}
      </h2>
      <div className="mt-4">{children}</div>
    </Card>
  );
}

export function LiveApp() {
  const id = useId();
  const { keys } = useKeys();
  const [file, setFile] = useState<File | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number | null>(null);
  const [probeError, setProbeError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [provider, setProvider] = useState<TranscribeProvider>("openai");
  const [models, setModels] = useState(TRANSCRIBE_DEFAULT_MODELS);
  const [references, setReferences] = useState<ReferenceClip[]>([]);
  const [running, setRunning] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [progress, setProgress] = useState<PartProgress[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<WorkspaceInput | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setAudioUrl(url);
    setDuration(null);
    setProbeError(null);
    let cancelled = false;
    probeDuration(file)
      .then((d) => !cancelled && setDuration(d))
      .catch(() => !cancelled && setProbeError("Your browser could not read this file's audio. Try MP3, M4A, WAV or WebM."));
    return () => {
      cancelled = true;
      URL.revokeObjectURL(url);
    };
  }, [file]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const plan = useMemo(
    () => (file && duration ? planTranscription(provider, file, duration) : null),
    [provider, file, duration],
  );
  const key = keys[provider];
  const activeRefs = provider === "openai" ? references : [];

  function pickFile(f: File | undefined) {
    if (!f) return;
    setFile(f);
    setError(null);
    setProgress([]);
  }

  async function start() {
    if (!file || !duration || !plan || !key) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setRunning(true);
    setError(null);
    setProgress(plan.parts.map((p) => ({ ...p, state: "queued" })));
    try {
      const out = await transcribe({
        provider,
        apiKey: key,
        model: models[provider].trim(),
        file,
        duration,
        plan,
        references: activeRefs,
        signal: controller.signal,
        onPreparing: setPreparing,
        onPart: (p) => setProgress((prev) => prev.map((x) => (x.index === p.index ? p : x))),
      });
      if (!out.segments.length) throw new Error("The provider returned no speech segments for this recording.");
      setResult({
        mode: "live",
        audioUrl: audioUrl!,
        sourceName: file.name,
        title: file.name.replace(/\.[^.]+$/, ""),
        duration,
        segments: mergeSameSpeaker(out.segments),
        stats: { rawSegments: out.segments.length, folded: out.folded, collapsedLoops: out.collapsedLoops, parts: out.parts },
        referenceNames: activeRefs.map((r) => r.name),
        context: "",
        template: DEFAULT_TEMPLATE,
        glossary: EMPTY_GLOSSARY,
      });
    } catch (err) {
      if ((err as Error).name !== "AbortError") setError((err as Error).message);
    } finally {
      setRunning(false);
      setPreparing(false);
      abortRef.current = null;
    }
  }

  function reset() {
    abortRef.current?.abort();
    setResult(null);
    setFile(null);
    setAudioUrl(null);
    setDuration(null);
    setProgress([]);
    setError(null);
  }

  if (result) {
    return (
      <Workspace
        input={result}
        headerExtra={
          <Button size="sm" variant="ghost" onClick={reset}>
            Start over
          </Button>
        }
      />
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">Use your own key</h1>
      <p className="mt-2 text-fg-secondary">
        Transcribe a recording with your own provider account, then name speakers, repair terminology and write minutes. Nothing
        is uploaded to this site.
      </p>

      <div className="mt-8 space-y-5">
        <SectionCard n={1} title="API keys" done={!!key}>
          <KeysPanel />
        </SectionCard>

        <SectionCard n={2} title="Recording" done={!!duration}>
          <label
            htmlFor={`${id}-file`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              pickFile(e.dataTransfer.files[0]);
            }}
            className={cx(
              "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
              dragging ? "border-fg bg-subtle" : "border-line hover:border-fg-muted hover:bg-subtle",
            )}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="size-8 text-fg-muted" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 18.75a6 6 0 0 0 6-6v-1.5m-6 7.5a6 6 0 0 1-6-6v-1.5m6 7.5v3.75m-3.75 0h7.5M12 15.75a3 3 0 0 1-3-3V4.5a3 3 0 1 1 6 0v8.25a3 3 0 0 1-3 3Z" />
            </svg>
            {file ? (
              <span className="mt-3 text-sm">
                <span className="font-medium text-fg">{file.name}</span>
                <span className="text-fg-muted">
                  {" "}
                  · {formatBytes(file.size)}
                  {duration ? ` · ${formatTimestamp(duration)}` : probeError ? "" : " · reading…"}
                </span>
              </span>
            ) : (
              <span className="mt-3 text-sm text-fg-secondary">
                <span className="font-medium text-fg underline underline-offset-2">Choose a file</span> or drag it here
              </span>
            )}
            <span className="mt-1 text-xs text-fg-muted">MP3, M4A, WAV, WebM, OGG, FLAC or MP4. Processed locally.</span>
            <input
              id={`${id}-file`}
              type="file"
              accept="audio/*,video/mp4,video/webm,.m4a,.mp3,.wav,.webm,.ogg,.flac,.mp4"
              className="sr-only"
              onChange={(e) => pickFile(e.target.files?.[0])}
            />
          </label>
          {probeError && (
            <p className="mt-2 text-sm text-danger" role="alert">
              {probeError}
            </p>
          )}
        </SectionCard>

        <SectionCard n={3} title="Transcription">
          <div className="grid gap-4 sm:grid-cols-2">
            <fieldset>
              <legend className="text-sm font-medium text-fg">Provider</legend>
              <div className="mt-1.5 grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
                {(Object.keys(PROVIDER_LABELS) as TranscribeProvider[]).map((p) => (
                  <label
                    key={p}
                    className={cx(
                      "cursor-pointer rounded-md px-2 py-1.5 text-center text-sm font-medium transition-colors has-focus-visible:outline-2 has-focus-visible:outline-fg",
                      provider === p ? "bg-surface text-fg shadow-sm" : "text-fg-secondary hover:text-fg",
                    )}
                  >
                    <input
                      type="radio"
                      name={`${id}-provider`}
                      value={p}
                      checked={provider === p}
                      onChange={() => setProvider(p)}
                      className="sr-only"
                    />
                    {PROVIDER_LABELS[p]}
                  </label>
                ))}
              </div>
            </fieldset>
            <Field label="Model" htmlFor={`${id}-model`}>
              <input
                id={`${id}-model`}
                value={models[provider]}
                onChange={(e) => setModels((m) => ({ ...m, [provider]: e.target.value }))}
                className={cx(inputClass, "font-mono")}
                spellCheck={false}
              />
            </Field>
          </div>
          {provider === "openai" ? (
            <div className="mt-5 border-t border-line pt-5">
              <h3 className="text-sm font-medium text-fg">Known voices</h3>
              <div className="mt-1">
                <ReferenceClips clips={references} onChange={setReferences} />
              </div>
            </div>
          ) : (
            <p className="mt-4 text-xs text-fg-muted">
              Gemini labels speakers A, B, C… in order of first appearance; you name them in the next step.
            </p>
          )}
        </SectionCard>

        <SectionCard n={4} title="Review and transcribe">
          {!plan ? (
            <p className="text-sm text-fg-muted">Add a recording to see the plan and cost estimate before anything is sent.</p>
          ) : (
            <div>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-4">
                <div>
                  <dt className="text-xs text-fg-muted">Duration</dt>
                  <dd className="font-medium tabular-nums">{formatTimestamp(duration!)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-fg-muted">Requests</dt>
                  <dd className="font-medium">{plan.parts.length === 1 ? "1 request" : `${plan.parts.length} parts`}</dd>
                </div>
                <div>
                  <dt className="text-xs text-fg-muted">Provider</dt>
                  <dd className="font-medium">{PROVIDER_LABELS[provider]}</dd>
                </div>
                <div>
                  <dt className="text-xs text-fg-muted">Estimated cost</dt>
                  <dd className="font-medium tabular-nums">≈ {formatCost(plan.estimatedCost)}</dd>
                </div>
              </dl>
              <p className="mt-3 text-xs text-fg-muted">
                File {plan.reason}.{" "}
                {provider === "openai"
                  ? "Priced at $0.006 per audio minute."
                  : "Approximate, from Gemini token pricing; check your console for exact billing."}
              </p>

              {progress.length > 0 && (
                <ol className="mt-4 divide-y divide-line rounded-lg ring-1 ring-line" aria-live="polite">
                  {preparing && (
                    <li className="flex items-center gap-2 px-3 py-2 text-sm text-fg-secondary">
                      <Spinner className="text-fg" /> Decoding and resampling audio in your browser…
                    </li>
                  )}
                  {progress.map((p) => (
                    <li key={p.index} className="flex items-start gap-3 px-3 py-2 text-sm">
                      <span className="mt-0.5 w-4 shrink-0">
                        {p.state === "uploading" ? (
                          <Spinner className="text-fg" />
                        ) : p.state === "done" ? (
                          <span className="text-emerald-600 dark:text-emerald-400">✓</span>
                        ) : p.state === "error" ? (
                          <span className="text-danger">!</span>
                        ) : p.state === "retrying" ? (
                          <span className="text-amber-600 dark:text-amber-400">↻</span>
                        ) : (
                          <span className="text-line">•</span>
                        )}
                      </span>
                      <span className="w-14 shrink-0 font-medium">Part {p.index}</span>
                      <span className="w-40 shrink-0 font-mono text-xs leading-5 text-fg-muted">
                        {formatTimestamp(p.start)} – {formatTimestamp(p.start + p.length)}
                      </span>
                      <span className={cx("min-w-0 flex-1 text-xs leading-5", p.state === "error" ? "text-danger" : "text-fg-muted")}>
                        {p.message ?? p.state}
                      </span>
                    </li>
                  ))}
                </ol>
              )}

              {error && (
                <p className="mt-4 rounded-lg bg-danger-bg p-3 text-sm text-danger ring-1 ring-danger/30" role="alert">
                  {error}
                </p>
              )}

              <div className="mt-5 flex flex-wrap items-center gap-3">
                <Button variant="primary" size="lg" onClick={start} disabled={running || !key || !models[provider].trim()}>
                  {running ? (
                    <>
                      <Spinner /> Transcribing…
                    </>
                  ) : (
                    `Transcribe (≈ ${formatCost(plan.estimatedCost)})`
                  )}
                </Button>
                {running && (
                  <Button variant="ghost" onClick={() => abortRef.current?.abort()}>
                    Cancel
                  </Button>
                )}
                {!key && <span className="text-sm text-fg-muted">Add your {PROVIDER_LABELS[provider]} key above first.</span>}
              </div>
            </div>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
