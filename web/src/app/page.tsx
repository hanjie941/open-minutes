import Link from "next/link";
import { ShieldIcon } from "@/components/ui";
import { GITHUB_URL, MAIN_SITE_LABEL, MAIN_SITE_URL } from "@/lib/site";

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
      <section className="relative overflow-hidden border-b border-line">
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(var(--color-dots)_1px,transparent_1px)] [mask-image:linear-gradient(to_bottom,black,transparent_85%)] bg-size-[18px_18px]"
          aria-hidden="true"
        />
        <div className="relative mx-auto max-w-6xl px-4 pt-20 pb-16 sm:px-6 sm:pt-28">
          <p className="inline-flex items-center gap-2 rounded-full bg-secondary px-3 py-1 text-xs font-medium text-fg-secondary">
            <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
            Open source · MIT · bring your own key
          </p>
          <h1 className="mt-6 max-w-3xl text-4xl font-semibold tracking-tight text-balance text-fg sm:text-5xl">
            Accurate meeting minutes from a recording, without handing your audio to another SaaS.
          </h1>
          <p className="mt-5 max-w-2xl text-lg text-pretty text-fg-secondary">
            open-minutes turns a meeting recording into a speaker-named, terminology-corrected transcript and structured minutes
            with decisions, owners and timestamps. It runs in your browser with your own OpenAI, Anthropic or Gemini key.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link
              href="/demo"
              className="inline-flex items-center justify-center rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-fg transition-colors duration-200 hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg"
            >
              Try the demo (no key needed)
            </Link>
            <Link
              href="/app"
              className="inline-flex items-center justify-center rounded-full bg-secondary px-5 py-2.5 text-sm font-medium text-secondary-fg transition-colors duration-200 hover:bg-secondary-hover hover:text-secondary-hover-fg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg"
            >
              Use your own key
            </Link>
          </div>
          <ol className="mt-12 flex flex-wrap items-center gap-2 text-sm text-fg-secondary" aria-label="Pipeline">
            {PIPELINE.map((step, i) => (
              <li key={step} className="flex items-center gap-2">
                {i > 0 && (
                  <span className="text-fg-muted" aria-hidden="true">
                    →
                  </span>
                )}
                <span className="rounded-full border border-line bg-page px-2.5 py-1">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
        <div className="grid gap-6 md:grid-cols-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="rounded-2xl border border-line bg-subtle p-6">
              <h2 className="font-semibold text-fg">{f.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-fg-secondary">{f.body}</p>
            </div>
          ))}
        </div>

        <div className="mt-6 flex gap-4 rounded-2xl border border-line bg-subtle p-6 text-sm text-fg-secondary">
          <ShieldIcon className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <div>
            <h2 className="font-semibold text-fg">Private by construction</h2>
            <p className="mt-1.5 max-w-3xl leading-relaxed">
              This site is static. Your key and audio go directly from your browser to the provider you choose; there is no
              backend that could see them. Keys are kept in memory, or in this tab&rsquo;s sessionStorage if you ask, and a
              strict Content Security Policy only allows connections to the three provider APIs.
            </p>
          </div>
        </div>
      </section>

      <section className="border-t border-line">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 className="text-xl font-semibold text-fg">Other ways to run it</h2>
          <p className="mt-2 max-w-2xl text-sm text-fg-secondary">
            The hosted app is one front end. The same engine ships as a Python package with more options.
          </p>
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {WORKFLOWS.map((w) => (
              <a
                key={w.title}
                href={w.href}
                target="_blank"
                rel="noreferrer"
                className="group rounded-2xl border border-line p-5 transition-colors duration-200 hover:border-fg-muted hover:bg-subtle"
              >
                <h3 className="flex items-center justify-between font-medium text-fg">
                  {w.title}
                  <span className="text-fg-muted transition-transform group-hover:translate-x-0.5 group-hover:text-fg" aria-hidden="true">
                    →
                  </span>
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-fg-secondary">{w.body}</p>
              </a>
            ))}
          </div>
        </div>
      </section>

      <section className="border-t border-line bg-subtle">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-12 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div>
            <h2 className="font-semibold text-fg">More from Jack Lee</h2>
            <p className="mt-1 text-sm text-fg-secondary">open-minutes is one of the projects on {MAIN_SITE_LABEL}.</p>
          </div>
          <a
            href={MAIN_SITE_URL}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 self-start rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-fg transition-colors duration-200 hover:bg-primary-hover sm:self-auto"
          >
            Visit {MAIN_SITE_LABEL} <span aria-hidden="true">→</span>
          </a>
        </div>
      </section>
    </>
  );
}
