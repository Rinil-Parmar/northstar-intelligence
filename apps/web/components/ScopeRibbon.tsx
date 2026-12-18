"use client";

import { useRole } from "@/lib/store";

export function ScopeRibbon() {
  const role = useRole((s) => s.role);
  return (
    <div className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border bg-panel px-3 py-2 text-[12px] text-muted">
      <span className="font-medium text-ink">Scope</span>
      <span>
        Harbour <span className="font-mono text-ink">{role}</span> collection
      </span>
      <span aria-hidden className="text-hairline">
        |
      </span>
      <span className="inline-flex items-center gap-1">
        <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-emerald" />
        PII auto-masked
      </span>
      <span aria-hidden className="text-hairline">
        |
      </span>
      <span className="inline-flex items-center gap-1">
        <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-emerald" />
        Zero external training
      </span>
    </div>
  );
}
