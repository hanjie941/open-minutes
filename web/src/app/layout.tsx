import type { Metadata, Viewport } from "next";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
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

export const viewport: Viewport = { themeColor: "#fafafa" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body className="flex min-h-dvh flex-col font-sans">
        <KeysProvider>
          <SiteHeader />
          <main className="flex-1">{children}</main>
          <SiteFooter />
        </KeysProvider>
      </body>
    </html>
  );
}
