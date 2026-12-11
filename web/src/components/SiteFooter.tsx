import { GITHUB_URL } from "@/lib/site";
import { GitHubIcon } from "./SiteHeader";

export function SiteFooter() {
  return (
    <footer className="border-t border-zinc-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-6 text-sm text-zinc-500 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <p>
          open-minutes is MIT-licensed. No backend sees your keys or audio: requests go straight from your browser to the
          provider.
        </p>
        <a href={GITHUB_URL} target="_blank" rel="noreferrer" className="flex shrink-0 items-center gap-1.5 hover:text-zinc-900">
          <GitHubIcon />
          hanjie941/open-minutes
        </a>
      </div>
    </footer>
  );
}
