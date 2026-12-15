import type { Metadata, Viewport } from "next";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { THEME_INIT_SCRIPT } from "@/components/ThemeToggle";
import { KeysProvider } from "@/lib/keys";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL("https://minutes.mrjacklee.com"),
  title: { default: "open-minutes: meeting minutes from a recording", template: "%s · open-minutes" },
  description:
    "Turn a meeting recording into accurate, speaker-named minutes. Open source, bring your own key, runs entirely in your browser.",
  openGraph: {
    title: "open-minutes",
    description: "Speaker-named, glossary-corrected meeting minutes. Bring your own key; nothing touches our server.",
    type: "website",
  },
  referrer: "no-referrer",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#09090b" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="flex min-h-dvh flex-col font-sans">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:rounded-full focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:text-primary-fg"
        >
          Skip to main content
        </a>
        <KeysProvider>
          <SiteHeader />
          <main id="main-content" className="flex-1">
            {children}
          </main>
          <SiteFooter />
        </KeysProvider>
      </body>
    </html>
  );
}
