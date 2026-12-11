import type { Metadata } from "next";
import { DemoWorkspace } from "./DemoWorkspace";

export const metadata: Metadata = {
  title: "Demo",
  description: "Explore open-minutes on a one-minute fictional meeting. No API key needed.",
};

export default function DemoPage() {
  return <DemoWorkspace />;
}
