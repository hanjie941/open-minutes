"use client";

import { useId, useState } from "react";
import { useKeys, type KeyProvider } from "@/lib/keys";
import { Button, cx, inputClass, ShieldIcon } from "./ui";

const PROVIDERS: { id: KeyProvider; label: string; placeholder: string; uses: string }[] = [
  { id: "openai", label: "OpenAI", placeholder: "sk-...", uses: "Transcription + minutes" },
  { id: "anthropic", label: "Anthropic", placeholder: "sk-ant-...", uses: "Minutes" },
  { id: "gemini", label: "Google Gemini", placeholder: "AIza...", uses: "Transcription + minutes" },
];

export function PrivacyNotice({ compact = false }: { compact?: boolean }) {
  return (
    <div className={cx("flex gap-3 rounded-lg bg-emerald-50 text-emerald-900 ring-1 ring-emerald-200", compact ? "p-3 text-xs" : "p-4 text-sm")}>
      <ShieldIcon className="mt-0.5 shrink-0 text-emerald-600" />
      <p>
        <strong className="font-semibold">Your key and audio go directly from your browser to the provider you choose;</strong>{" "}
        this site has no backend that sees them. Keys stay in memory unless you tick &ldquo;remember in this tab&rdquo;, which
        uses sessionStorage and is cleared when the tab closes.
      </p>
    </div>
  );
}

export function KeysPanel({
  only,
  compact = false,
}: {
  only?: KeyProvider[];
  compact?: boolean;
}) {
  const { keys, setKey, remember, setRemember, forget, hasAny } = useKeys();
  const [reveal, setReveal] = useState(false);
  const id = useId();
  const providers = only ? PROVIDERS.filter((p) => only.includes(p.id)) : PROVIDERS;

  return (
    <div className="space-y-4">
      {!compact && <PrivacyNotice />}
      <div className={cx("grid gap-3", providers.length > 1 && "sm:grid-cols-3")}>
        {providers.map((p) => (
          <div key={p.id}>
            <label htmlFor={`${id}-${p.id}`} className="flex items-baseline justify-between text-sm font-medium text-zinc-800">
              {p.label} key
              <span className="text-xs font-normal text-zinc-500">{p.uses}</span>
            </label>
            <input
              id={`${id}-${p.id}`}
              type={reveal ? "text" : "password"}
              autoComplete="off"
              spellCheck={false}
              placeholder={p.placeholder}
              value={keys[p.id]}
              onChange={(e) => setKey(p.id, e.target.value)}
              className={cx(inputClass, "mt-1.5 font-mono")}
            />
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        <label className="flex items-center gap-2 text-zinc-700">
          <input
            type="checkbox"
            checked={remember}
            onChange={(e) => setRemember(e.target.checked)}
            className="size-4 rounded border-zinc-300 text-indigo-600 focus:ring-indigo-600"
          />
          Remember in this tab
        </label>
        <label className="flex items-center gap-2 text-zinc-700">
          <input
            type="checkbox"
            checked={reveal}
            onChange={(e) => setReveal(e.target.checked)}
            className="size-4 rounded border-zinc-300 text-indigo-600 focus:ring-indigo-600"
          />
          Show keys
        </label>
        <Button variant="danger" size="sm" onClick={forget} disabled={!hasAny && !remember} className="ml-auto">
          Forget keys
        </Button>
      </div>
      {compact && <PrivacyNotice compact />}
    </div>
  );
}
