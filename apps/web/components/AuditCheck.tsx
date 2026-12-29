"use client";

import { useState } from "react";

import type { AuditCheckResult } from "@/lib/types";

type Log = "lighthouse" | "harbour" | "navigator" | "credit";

const LOGS: { key: Log; name: string }[] = [
  { key: "lighthouse", name: "Activity log" },
  { key: "harbour", name: "Data access log" },
  { key: "navigator", name: "Page approvals" },
  { key: "credit", name: "Credit reviews" },
];

type Results = Record<Log, AuditCheckResult | null>;

// Asks each service to re-check every audit record against its seal. It reads the whole log, so it runs
// when someone asks and never on page load.
export function AuditCheck() {
  const [checking, setChecking] = useState(false);
  const [results, setResults] = useState<Results | null>(null);
  const [failed, setFailed] = useState(false);

  async function check() {
    setChecking(true);
    setFailed(false);
    setResults(null);
    try {
      const r = await fetch("/api/audit/verify", { cache: "no-store" });
      if (r.ok) setResults((await r.json()) as Results);
      else setFailed(true);
    } catch {
      setFailed(true);
    } finally {
      setChecking(false);
    }
  }

  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md bg-slate-50 px-3 py-2">
      <button
        onClick={check}
        disabled={checking}
        className="rounded border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40"
      >
        {checking ? "Checking..." : "Check for tampering"}
      </button>
      <div role="status" className="flex flex-1 flex-wrap gap-x-4 gap-y-1 text-[12px]">
        {!results && !failed && (
          <span className="text-slate-500">Confirms no audit record was changed, added or removed.</span>
        )}
        {failed && <span className="text-red-700">The check could not run. Try again.</span>}
        {results &&
          LOGS.map(({ key, name }) => {
            const r = results[key];
            if (!r) return <span key={key} className="text-amber-700">{name}: could not be checked</span>;
            return r.intact ? (
              <span key={key} className="text-emerald-700">
                {name}: intact, {r.records.toLocaleString("en-US")} records
              </span>
            ) : (
              <span key={key} className="font-semibold text-red-700">
                {name}: tampering found. {r.problem}
              </span>
            );
          })}
      </div>
    </div>
  );
}
