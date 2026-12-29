"use client";

import { useState } from "react";

import { useToast } from "@/components/Toast";
import { agentName } from "@/lib/agents";
import type { ControlChange, GuardrailInfo } from "@/lib/types";

// Control changes one Compliance officer asked for and a different one has to approve. The person who asked
// can only take it back. Lighthouse enforces both; this only decides which buttons make sense.
export function PendingChanges({
  changes,
  total,
  guardrails,
  canManage,
  onDecided,
}: {
  changes: ControlChange[];
  total: number;
  guardrails: GuardrailInfo[] | null;
  canManage: boolean;
  onDecided: () => Promise<void>;
}) {
  const { toast } = useToast();
  const [deciding, setDeciding] = useState<string | null>(null);

  async function decide(c: ControlChange, action: "approve" | "reject") {
    setDeciding(c.id);
    try {
      const r = await fetch(`/api/changes/${c.id}/decide`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ action }),
      });
      if (r.ok) {
        toast("success", action === "approve" ? "Approved. The change is live." : c.mine ? "Request withdrawn." : "Turned down.");
      } else {
        const data = await r.json().catch(() => ({}));
        toast("error", data?.detail?.reasons?.[0] ?? "The decision was not saved.");
      }
      await onDecided();
    } catch {
      toast("error", "Could not reach the Lighthouse service.");
    } finally {
      setDeciding(null);
    }
  }

  if (changes.length === 0) return null;

  const describe = (c: ControlChange) => {
    if (c.kind === "agent") return `Restart ${agentName(c.target)}`;
    const name = guardrails?.find((g) => g.key === c.target)?.name ?? c.target;
    return `Turn ${c.turn_on ? "on" : "off"} ${name}`;
  };

  return (
    <section aria-labelledby="pending-changes" className="rounded-lg border border-amber-200 bg-white p-5">
      <h2 id="pending-changes" className="font-display text-[15px] font-semibold text-slate-900">
        Changes waiting for approval
        <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">{total}</span>
      </h2>
      <p className="mt-0.5 text-[11px] text-slate-500">
        Nothing changes until a second person in Compliance approves. You cannot approve your own request.
      </p>
      <ul className="mt-3 flex flex-col">
        {changes.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-3 border-t border-slate-100 py-3">
            <div className="min-w-[220px] flex-1">
              <div className="text-[13px] font-medium text-slate-900">{describe(c)}</div>
              <div className="mt-0.5 text-[12px] text-slate-600">{c.reason}</div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                Asked by {c.mine ? "you" : c.proposed_by},{" "}
                {new Date(c.proposed_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}
              </div>
            </div>
            {canManage && (
              <div className="flex flex-shrink-0 gap-2">
                {!c.mine && (
                  <button
                    onClick={() => decide(c, "approve")}
                    disabled={deciding !== null}
                    className="rounded bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40"
                  >
                    Approve
                  </button>
                )}
                <button
                  onClick={() => decide(c, "reject")}
                  disabled={deciding !== null}
                  className="rounded border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40"
                >
                  {c.mine ? "Withdraw" : "Turn down"}
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
