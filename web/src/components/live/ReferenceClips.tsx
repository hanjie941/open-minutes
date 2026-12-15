"use client";

import { useId, useState } from "react";
import { blobToDataUrl, probeDuration } from "@/lib/audio/process";
import type { ReferenceClip } from "@/lib/providers/transcribe";
import { Button, cx, inputClass } from "../ui";

const MAX_REFERENCES = 4;
const MIN_SECONDS = 2;
const MAX_SECONDS = 10;

export function ReferenceClips({ clips, onChange }: { clips: ReferenceClip[]; onChange: (clips: ReferenceClip[]) => void }) {
  const id = useId();
  const [name, setName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [inputKey, setInputKey] = useState(0);

  async function add() {
    if (!file || !name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      if (clips.some((c) => c.name === name.trim())) throw new Error("That name already has a reference clip.");
      const duration = await probeDuration(file);
      if (duration < MIN_SECONDS || duration > MAX_SECONDS) {
        throw new Error(`Reference clips must be ${MIN_SECONDS}–${MAX_SECONDS} s long (this one is ${duration.toFixed(1)} s).`);
      }
      onChange([...clips, { name: name.trim(), dataUrl: await blobToDataUrl(file), duration }]);
      setName("");
      setFile(null);
      setInputKey((k) => k + 1);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="text-sm text-fg-secondary">
        Optional. Attach a short clip of a known voice and OpenAI labels that person by name directly. Up to {MAX_REFERENCES},{" "}
        {MIN_SECONDS}–{MAX_SECONDS} s each.
      </p>
      {clips.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {clips.map((c) => (
            <li key={c.name} className="flex items-center gap-2 rounded-full bg-muted py-1 pr-1 pl-3 text-sm">
              {c.name} <span className="text-xs text-fg-muted">{c.duration.toFixed(1)} s</span>
              <button
                type="button"
                onClick={() => onChange(clips.filter((x) => x !== c))}
                aria-label={`Remove reference for ${c.name}`}
                className="grid size-5 place-items-center rounded-full text-fg-muted hover:bg-line hover:text-fg"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      {clips.length < MAX_REFERENCES && (
        <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="sm:w-40">
            <label htmlFor={`${id}-name`} className="text-xs font-medium text-fg-secondary">
              Name
            </label>
            <input
              id={`${id}-name`}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={cx(inputClass, "mt-1")}
              placeholder="e.g. Maya"
            />
          </div>
          <div className="flex-1">
            <label htmlFor={`${id}-file`} className="text-xs font-medium text-fg-secondary">
              Voice clip
            </label>
            <input
              key={inputKey}
              id={`${id}-file`}
              type="file"
              accept="audio/*"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm text-fg-secondary file:mr-3 file:rounded-md file:border-0 file:bg-muted file:px-3 file:py-2 file:text-sm file:font-medium file:text-fg hover:file:bg-line"
            />
          </div>
          <Button onClick={add} disabled={!file || !name.trim() || busy}>
            Add reference
          </Button>
        </div>
      )}
      {error && (
        <p className="mt-2 text-xs text-danger" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
