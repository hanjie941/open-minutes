import type { ButtonHTMLAttributes, ReactNode } from "react";

export function cx(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-primary text-primary-fg enabled:hover:bg-primary-hover disabled:opacity-40",
  secondary: "bg-secondary text-secondary-fg enabled:hover:bg-secondary-hover enabled:hover:text-secondary-hover-fg disabled:opacity-50",
  ghost: "text-fg-secondary enabled:hover:bg-hover enabled:hover:text-fg disabled:opacity-40",
  danger: "text-danger ring-1 ring-inset ring-danger/30 enabled:hover:bg-danger-bg disabled:opacity-40",
};

export function Button({
  variant = "secondary",
  size = "md",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" | "lg" }) {
  return (
    <button
      type="button"
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-full font-medium transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg disabled:cursor-not-allowed",
        size === "sm" && "px-2.5 py-1.5 text-xs",
        size === "md" && "px-3.5 py-2 text-sm",
        size === "lg" && "px-5 py-2.5 text-base",
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx("rounded-2xl border border-line bg-surface", className)}>{children}</div>;
}

export function Badge({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <span className={cx("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", className)}>
      {children}
    </span>
  );
}

export function Stat({ value, label, hint }: { value: ReactNode; label: string; hint?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-surface px-4 py-3" title={hint}>
      <div className="font-mono text-xl font-semibold tabular-nums text-fg">{value}</div>
      <div className="mt-0.5 text-xs text-fg-muted">{label}</div>
    </div>
  );
}

export function StepHeader({ title, description, actions }: { title: string; description: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h2 className="text-lg font-semibold text-fg">{title}</h2>
        <p className="mt-1 max-w-2xl text-sm text-fg-secondary">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Field({ label, htmlFor, hint, children }: { label: string; htmlFor: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="block text-sm font-medium text-fg">
        {label}
      </label>
      <div className="mt-1.5">{children}</div>
      {hint && <p className="mt-1 text-xs text-fg-muted">{hint}</p>}
    </div>
  );
}

export const inputClass =
  "block w-full rounded-lg border-0 bg-page px-3 py-2 text-sm text-fg ring-1 ring-inset ring-line placeholder:text-fg-muted focus:ring-2 focus:ring-inset focus:ring-fg focus:outline-none";

export const checkboxClass = "size-4 rounded accent-primary";

export const textareaClass = cx(inputClass, "font-mono text-[13px] leading-relaxed");

export function Spinner({ className }: { className?: string }) {
  return (
    <svg className={cx("size-4 animate-spin", className)} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeOpacity="0.25" strokeWidth="4" />
      <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}

export function PlayIcon({ playing }: { playing: boolean }) {
  return playing ? (
    <svg viewBox="0 0 20 20" fill="currentColor" className="size-4" aria-hidden="true">
      <rect x="5" y="5" width="10" height="10" rx="1.5" />
    </svg>
  ) : (
    <svg viewBox="0 0 20 20" fill="currentColor" className="size-4" aria-hidden="true">
      <path d="M6.3 4.2A1 1 0 0 0 4.8 5v10a1 1 0 0 0 1.5.8l8.4-5a1 1 0 0 0 0-1.7l-8.4-5Z" />
    </svg>
  );
}

export function DownloadIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className="size-4" aria-hidden="true">
      <path d="M10.75 2.75a.75.75 0 0 0-1.5 0v8.6L6.3 8.24a.75.75 0 1 0-1.1 1.02l4.25 4.5a.75.75 0 0 0 1.1 0l4.25-4.5a.75.75 0 0 0-1.1-1.02l-2.95 3.1V2.75Z" />
      <path d="M3.5 12.75a.75.75 0 0 0-1.5 0v2.5A2.75 2.75 0 0 0 4.75 18h10.5A2.75 2.75 0 0 0 18 15.25v-2.5a.75.75 0 0 0-1.5 0v2.5c0 .69-.56 1.25-1.25 1.25H4.75c-.69 0-1.25-.56-1.25-1.25v-2.5Z" />
    </svg>
  );
}

export function ShieldIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className={cx("size-5", className)} aria-hidden="true">
      <path
        fillRule="evenodd"
        d="M9.66 1.8a.75.75 0 0 1 .68 0c1.95.98 4.06 1.6 6.24 1.82a.75.75 0 0 1 .67.75v4.13c0 4.33-2.73 8.05-6.98 9.67a.75.75 0 0 1-.54 0C5.48 16.55 2.75 12.83 2.75 8.5V4.37a.75.75 0 0 1 .67-.75A17.8 17.8 0 0 0 9.66 1.8Zm3.6 6.4a.75.75 0 1 0-1.13-.98l-2.9 3.32-1.4-1.4a.75.75 0 0 0-1.06 1.06l1.97 1.97a.75.75 0 0 0 1.1-.04l3.42-3.93Z"
        clipRule="evenodd"
      />
    </svg>
  );
}
