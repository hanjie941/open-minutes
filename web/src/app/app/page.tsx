import type { Metadata } from "next";
import { LiveApp } from "@/components/live/LiveApp";

export const metadata: Metadata = {
  title: "Use your own key",
  description: "Transcribe a meeting and write minutes with your own OpenAI, Anthropic or Gemini key, directly from your browser.",
};

export default function AppPage() {
  return <LiveApp />;
}
