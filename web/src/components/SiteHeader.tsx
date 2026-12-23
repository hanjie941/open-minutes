import Link from "next/link";
import { GITHUB_URL, MAIN_SITE_LABEL, MAIN_SITE_URL } from "@/lib/site";
import { ThemeToggle } from "./ThemeToggle";

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2 font-semibold tracking-tight text-fg">
      <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-fg" aria-hidden="true">
        <svg viewBox="0 0 20 20" fill="none" className="size-4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          <path d="M4 6h12M4 10h8M4 14h10" />
        </svg>
      </span>
      <span className={compact ? "hidden sm:inline" : undefined}>open-minutes</span>
    </span>
  );
}

const navLink = "rounded-full px-3 py-1.5 text-fg-secondary transition-colors hover:bg-hover hover:text-fg";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-page/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-2 px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-2 text-sm">
          <a
            href={MAIN_SITE_URL}
            className="flex shrink-0 items-center gap-1 rounded-full py-1 pr-1 font-medium text-fg-secondary transition-colors hover:text-fg"
            title={`Back to ${MAIN_SITE_LABEL}`}
          >
            <ArrowLeftIcon />
            {MAIN_SITE_LABEL}
          </a>
          <span className="text-line" aria-hidden="true">
            /
          </span>
          <Link href="/" aria-label="open-minutes home">
            <Logo compact />
          </Link>
        </div>
        <nav className="flex items-center gap-0.5 text-sm" aria-label="Main">
          <Link href="/demo" className={navLink}>
            Demo
          </Link>
          <Link href="/app" className={navLink}>
            <span className="sm:hidden">Your key</span>
            <span className="hidden sm:inline">Use your key</span>
          </Link>
          <a href={GITHUB_URL} className={`${navLink} hidden items-center gap-1.5 sm:flex`} target="_blank" rel="noreferrer">
            <GitHubIcon />
            GitHub
          </a>
          <ThemeToggle />
        </nav>
      </div>
    </header>
  );
}

export function ArrowLeftIcon() {
  return (
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="size-3.5" aria-hidden="true">
      <path d="M13 8H3M7 4 3 8l4 4" />
    </svg>
  );
}

export function GitHubIcon() {
  return (
    <svg viewBox="0 0 16 16" fill="currentColor" className="size-4" aria-hidden="true">
      <path d="M8 0C3.58 0 0 3.58 0 8a8 8 0 0 0 5.47 7.59c.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.05-.49.05-.49.8.06 1.23.83 1.23.83.72 1.22 1.87.87 2.33.66.07-.52.28-.87.5-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
    </svg>
  );
}
