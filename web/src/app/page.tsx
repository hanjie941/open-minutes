import Link from "next/link";
import { GITHUB_URL } from "@/lib/site";

const FEATURES = [
  {
    title: "Speaker-named transcript",
    body: "Diarized transcription, phantom speakers folded away, and a clip per speaker so you can name them by ear.",
  },
  {
    title: "Glossary repair, logged",
    body: "Known mis-hearings of product names and jargon are fixed deterministically, with a diff of every change.",
  },
  {
    title: "Minutes that don't guess",
    body: "Decisions, owners and dates cite timestamps. Anything not said is marked [TO BE CONFIRMED], never invented.",
  },
];

const WORKFLOWS = [
  {
    title: "Command-line tool",
    body: "pip-installable Python CLI: transcribe, name speakers, repair and write minutes in one command.",
    href: `${GITHUB_URL}#command-line`,
  },
  {
    title: "Local web UI",
    body: "Run the same pipeline on your own machine with a browser front end. Audio never leaves your computer.",
    href: `${GITHUB_URL}#local-ui`,
  },
  {
    title: "Cursor, Claude Code & Codex",
    body: "Agent instructions so your coding assistant can drive open-minutes end to end inside your editor.",
    href: `${GITHUB_URL}#agent-workflows`,
  },
];

const PIPELINE = ["Transcribe", "Name speakers", "Repair glossary", "Write minutes", "Export .md / .docx"];

export default function Home() {
  return (
    <>
      <section className="relative overflow-hidden border-b border-zinc-200 bg-white">
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(79,70,229,0.08),transparent_60%)]"
          aria-hidden="true"
        />
        <div className="relative mx-auto max-w-6xl px-4 pt-20 pb-16 sm:px-6 sm:pt-28">
          <p className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-xs font-medium text-zinc-600 ring-1 ring-zinc-200">
            <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
            Open source · MIT · bring your own key
          </p>
          <h1 className="mt-6 max-w-3xl text-4xl font-semibold tracking-tight text-balance text-zinc-900 sm:text-5xl">
            Accurate meeting minutes from a recording, without handing your audio to another SaaS.
          </h1>
          <p className="mt-5 max-w-2xl text-lg text-pretty text-zinc-600">
            open-minutes turns a meeting recording into a speaker-named, terminology-corrected transcript and structured minutes
            with decisions, owners and timestamps. It runs in your browser with your own OpenAI, Anthropic or Gemini key.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link
              href="/demo"
              className="inline-flex items-center justify-center rounded-lg bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
            >
              Try the demo (no key needed)
            </Link>
            <Link
              href="/app"
              className="inline-flex items-center justify-center rounded-lg bg-white px-5 py-3 text-sm font-semibold text-zinc-900 shadow-sm ring-1 ring-zinc-300 ring-inset hover:bg-zinc-50"
            >
              Use your own key
            </Link>
          </div>
          <ol className="mt-12 flex flex-wrap items-center gap-2 text-sm text-zinc-600" aria-label="Pipeline">
            {PIPELINE.map((step, i) => (
              <li key={step} className="flex items-center gap-2">
                {i > 0 && (
                  <span className="text-zinc-300" aria-hidden="true">
                    →
                  </span>
                )}
                <span className="rounded-md bg-zinc-100 px-2.5 py-1">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="grid gap-6 md:grid-cols-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="rounded-xl border border-zinc-200 bg-white p-6 shadow-sm">
              <h2 className="font-semibold text-zinc-900">{f.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-zinc-600">{f.body}</p>
            </div>
          ))}
        </div>

        <div className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50 p-6 text-sm text-emerald-900">
          <h2 className="font-semibold">Private by construction</h2>
          <p className="mt-1.5 max-w-3xl leading-relaxed">
            This site is static. Your key and audio go directly from your browser to the provider you choose; there is no
            backend that could see them. Keys are kept in memory, or in this tab&rsquo;s sessionStorage if you ask, and a
            strict Content Security Policy only allows connections to the three provider APIs.
          </p>
        </div>
      </section>

      <section className="border-t border-zinc-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="text-xl font-semibold text-zinc-900">Other ways to run it</h2>
          <p className="mt-2 max-w-2xl text-sm text-zinc-600">
            The hosted app is one front end. The same engine ships as a Python package with more options.
          </p>
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {WORKFLOWS.map((w) => (
              <a
                key={w.title}
                href={w.href}
                target="_blank"
                rel="noreferrer"
                className="group rounded-xl border border-zinc-200 p-5 transition-colors hover:border-indigo-300 hover:bg-indigo-50/40"
              >
                <h3 className="flex items-center justify-between font-medium text-zinc-900">
                  {w.title}
                  <span className="text-zinc-400 transition-transform group-hover:translate-x-0.5 group-hover:text-indigo-600" aria-hidden="true">
                    →
                  </span>
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-zinc-600">{w.body}</p>
              </a>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
