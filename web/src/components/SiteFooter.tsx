import { GITHUB_URL, MAIN_SITE_LABEL, MAIN_SITE_URL } from "@/lib/site";
import { GitHubIcon } from "./SiteHeader";

const pill =
  "inline-flex shrink-0 items-center gap-1.5 rounded-full bg-secondary px-3 py-1 text-sm text-secondary-fg transition-colors duration-200 hover:bg-secondary-hover hover:text-secondary-hover-fg";

export function SiteFooter() {
  return (
    <footer className="border-t border-line bg-page">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 text-sm text-fg-muted sm:px-6 md:flex-row md:items-center md:justify-between">
        <div className="space-y-1">
          <p>
            A project by{" "}
            <a href={MAIN_SITE_URL} className="font-medium text-fg underline decoration-line underline-offset-2 transition-colors hover:decoration-fg">
              Jack Lee
            </a>
            . MIT-licensed.
          </p>
          <p>No backend sees your keys or audio: requests go straight from your browser to the provider.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a href={MAIN_SITE_URL} className={pill}>
            {MAIN_SITE_LABEL}
          </a>
          <a href={GITHUB_URL} target="_blank" rel="noreferrer" className={pill}>
            <GitHubIcon />
            hanjie941/open-minutes
          </a>
        </div>
      </div>
    </footer>
  );
}
