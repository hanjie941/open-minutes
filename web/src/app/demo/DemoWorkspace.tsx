"use client";

import Link from "next/link";
import { useMemo } from "react";
import { Workspace } from "@/components/workspace/Workspace";
import { buildDemoInput } from "@/demo/demo";

export function DemoWorkspace() {
  const input = useMemo(buildDemoInput, []);
  return (
    <>
      <div className="border-b border-indigo-100 bg-indigo-50/60">
        <p className="mx-auto max-w-6xl px-4 py-2.5 text-sm text-indigo-900 sm:px-6">
          <strong className="font-semibold">Demo mode:</strong> a one-minute fictional product sync, already transcribed. Every
          step below runs the real engine in your browser.{" "}
          <Link href="/app" className="font-medium underline decoration-indigo-300 underline-offset-2 hover:decoration-indigo-600">
            Use your own recording →
          </Link>
        </p>
      </div>
      <Workspace input={input} />
    </>
  );
}
