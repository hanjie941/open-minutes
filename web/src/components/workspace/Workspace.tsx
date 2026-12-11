"use client";

import { useMemo, useState } from "react";
import {
  applyGlossary,
  applySpeakerMap,
  formatTimestamp,
  GlossaryError,
  glossaryTerms,
  mergeSameSpeaker,
  parseGlossary,
  renderRepairLog,
  renderTranscriptForPrompt,
  UNCLEAR,
  uniqueLabels,
  type GlossaryRule,
} from "@/lib/engine";
import { downloadBlob, downloadText, fileStem } from "@/lib/export/download";
import { buildUserMessage, MINUTES_SYSTEM_PROMPT, namesFromContext } from "@/lib/prompts";
import { useClipPlayer } from "@/lib/useClipPlayer";
import { Button, cx } from "../ui";
import { GlossaryStep } from "./GlossaryStep";
import { MinutesStep, type ExportActions, type MinutesState } from "./MinutesStep";
import { SpeakersStep } from "./SpeakersStep";
import { makeSpeakerColor } from "./speakerColors";
import { TranscriptStep } from "./TranscriptStep";
import type { WorkspaceInput } from "./types";

const STEPS = ["Transcript", "Name speakers", "Glossary repair", "Minutes"] as const;

function parseSafe(text: string): { rules: GlossaryRule[]; error: string | null } {
  try {
    return { rules: parseGlossary(text), error: null };
  } catch (err) {
    return { rules: [], error: err instanceof GlossaryError ? err.message : String(err) };
  }
}

export function Workspace({ input, headerExtra }: { input: WorkspaceInput; headerExtra?: React.ReactNode }) {
  const [step, setStep] = useState(0);
  const [names, setNames] = useState<Record<string, string>>(input.initialNames ?? {});
  const [glossary, setGlossary] = useState(input.glossary);
  const [context, setContext] = useState(input.context);
  const [template, setTemplate] = useState(input.template);
  const [title, setTitle] = useState(input.title);
  const [minutes, setMinutes] = useState<MinutesState | null>(
    input.minutes ? { markdown: input.minutes, origin: "sample", label: "Pre-generated sample", basis: null } : null,
  );
  const player = useClipPlayer(input.audioUrl);
  const stem = fileStem(input.sourceName);

  const labels = useMemo(() => uniqueLabels(input.segments), [input.segments]);
  const nameable = useMemo(
    () => labels.filter((l) => l !== UNCLEAR && !input.referenceNames.includes(l)),
    [labels, input.referenceNames],
  );

  const speakerMap = useMemo(() => {
    const map: Record<string, string> = {};
    for (const label of nameable) {
      const name = names[label]?.trim();
      if (name) map[label] = name;
    }
    return map;
  }, [names, nameable]);

  const named = useMemo(
    () => mergeSameSpeaker(applySpeakerMap(input.segments, speakerMap).segments),
    [input.segments, speakerMap],
  );

  const { rules, error: glossaryError } = useMemo(() => parseSafe(glossary), [glossary]);
  const repaired = useMemo(() => applyGlossary(named, rules), [named, rules]);
  const terms = useMemo(() => glossaryTerms(rules), [rules]);

  const suggestions = useMemo(() => {
    const typed = Object.values(names).map((n) => n.trim()).filter(Boolean);
    return [...new Set([...namesFromContext(context), ...input.referenceNames, ...typed])];
  }, [context, names, input.referenceNames]);

  const colorFor = useMemo(() => makeSpeakerColor(labels, names), [labels, names]);

  const userMessage = useMemo(
    () =>
      buildUserMessage({
        template,
        title: title.trim() || stem,
        source: input.sourceName,
        duration: formatTimestamp(input.duration),
        context,
        glossaryTerms: terms,
        segments: repaired.segments,
      }),
    [template, title, stem, input.sourceName, input.duration, context, terms, repaired.segments],
  );

  const exports: ExportActions = {
    markdown: () => minutes && downloadText(`${minutes.markdown.trimEnd()}\n`, `${stem}.minutes.md`, "text/markdown"),
    docx: async () => {
      if (!minutes) return;
      const { minutesToDocxBlob } = await import("@/lib/export/docx");
      downloadBlob(await minutesToDocxBlob(minutes.markdown), `${stem}.minutes.docx`);
    },
    transcript: () => downloadText(renderTranscriptForPrompt(repaired.segments), `${stem}.transcript.txt`),
    repairLog: () => downloadText(renderRepairLog(repaired.entries), `${stem}.repairs.txt`),
    speakerMap: () => downloadText(`${JSON.stringify(speakerMap, null, 2)}\n`, `${stem}.speakers.json`, "application/json"),
  };

  const namedCount = Object.keys(speakerMap).length;
  const badges = [
    `${input.segments.length} lines`,
    `${namedCount}/${nameable.length} named`,
    glossaryError ? "invalid" : `${repaired.entries.length} fixes`,
    minutes ? "ready" : "",
  ];

  return (
    <div>
      <div className="sticky top-14 z-20 border-b border-zinc-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-3 sm:px-6 md:flex-row md:items-center md:justify-between">
          <nav aria-label="Workspace steps" className="-mx-1 overflow-x-auto">
            <ol className="flex min-w-max items-center gap-1 px-1">
              {STEPS.map((label, i) => (
                <li key={label} className="flex items-center gap-1">
                  {i > 0 && <span className="h-px w-4 bg-zinc-300" aria-hidden="true" />}
                  <button
                    type="button"
                    onClick={() => setStep(i)}
                    aria-current={step === i ? "step" : undefined}
                    className={cx(
                      "flex items-center gap-2 rounded-full py-1 pr-3 pl-1 text-sm transition-colors",
                      step === i ? "bg-indigo-50 text-indigo-800" : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900",
                    )}
                  >
                    <span
                      className={cx(
                        "grid size-6 place-items-center rounded-full text-xs font-semibold",
                        step === i ? "bg-indigo-600 text-white" : i < step ? "bg-indigo-100 text-indigo-700" : "bg-zinc-200 text-zinc-600",
                      )}
                    >
                      {i + 1}
                    </span>
                    <span className="font-medium">{label}</span>
                    {badges[i] && <span className="hidden text-xs text-zinc-400 lg:inline">{badges[i]}</span>}
                  </button>
                </li>
              ))}
            </ol>
          </nav>
          <div className="flex items-center gap-3 text-xs text-zinc-500">
            <span className="truncate font-mono" title={input.sourceName}>
              {input.sourceName} · {formatTimestamp(input.duration)}
            </span>
            {headerExtra}
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {step === 0 && (
          <TranscriptStep
            segments={input.segments}
            stats={input.stats}
            speakers={labels.filter((l) => l !== UNCLEAR).length}
            player={player}
            colorFor={colorFor}
          />
        )}
        {step === 1 && (
          <SpeakersStep
            segments={input.segments}
            labels={nameable}
            referenceNames={input.referenceNames}
            names={names}
            onNameChange={(label, name) => setNames((prev) => ({ ...prev, [label]: name }))}
            suggestions={suggestions}
            player={player}
            colorFor={colorFor}
            onDownloadMap={exports.speakerMap}
          />
        )}
        {step === 2 && (
          <GlossaryStep
            glossary={glossary}
            onGlossaryChange={setGlossary}
            error={glossaryError}
            terms={terms}
            entries={repaired.entries}
            colorFor={colorFor}
            onDownloadLog={exports.repairLog}
            onReset={glossary !== input.glossary ? () => setGlossary(input.glossary) : undefined}
          />
        )}
        {step === 3 && (
          <MinutesStep
            mode={input.mode}
            minutes={minutes}
            onMinutes={setMinutes}
            systemPrompt={MINUTES_SYSTEM_PROMPT}
            userMessage={userMessage}
            title={title}
            onTitle={setTitle}
            context={context}
            onContext={setContext}
            template={template}
            onTemplate={setTemplate}
            exports={exports}
          />
        )}

        <div className="mt-10 flex items-center justify-between border-t border-zinc-200 pt-6">
          <Button variant="ghost" onClick={() => setStep((s) => s - 1)} disabled={step === 0}>
            ← Back
          </Button>
          {step < STEPS.length - 1 && (
            <Button
              variant="primary"
              onClick={() => {
                player.stop();
                setStep((s) => s + 1);
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            >
              Next: {STEPS[step + 1]} →
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
