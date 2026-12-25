"use client";

import { useCallback, useEffect, useState } from "react";

import { useToast } from "@/components/Toast";
import type {
  AuditEntry,
  GuardrailInfo,
  KillSwitchState,
  MetricsResponse,
  ModelInfo,
} from "@/lib/types";

const CHECK = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#059669" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
    <path d="M3 8.5l3 3 7-7" />
  </svg>
);

const DECISION_CLASS: Record<string, string> = {
  allow: "bg-green-50 text-emerald-600",
  block: "bg-red-50 text-red-600",
  quarantine: "bg-amber-50 text-amber-600",
  halt: "bg-red-50 text-red-600",
};

const ACTION_CLASS: Record<string, string> = {
  block: "text-red-600",
  quarantine: "text-amber-600",
  allow: "text-emerald-600",
};

// Fallback only: the registry is normally live/seeded.
const DEMO_MODELS: ModelInfo[] = [
  { model_id: "credit-risk-scorer", owner: "Risk Analytics", risk_tier: 1, purpose: "Commercial credit scoring" },
  { model_id: "aml-screening-model", owner: "Financial Crime", risk_tier: 1, purpose: "Transaction screening" },
];

async function getJson<T>(url: string): Promise<T | null> {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

function fmtTime(iso: string | null): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "-" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-slate-200 bg-white p-5 ${className}`}>{children}</div>;
}

function CardTitle({ title, sub }: { title: string; sub?: string }) {
  return (
    <div>
      <div className="font-display text-[15px] font-semibold text-slate-900">{title}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </div>
  );
}

function LivePill({ live }: { live: boolean }) {
  return (
    <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${live ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-500"}`}>
      {live ? "live" : "offline"}
    </span>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "emerald" | "red" }) {
  const c = tone === "emerald" ? "text-emerald-600" : tone === "red" ? "text-red-600" : "text-slate-900";
  return (
    <div className="min-w-[72px] flex-1 rounded-md bg-slate-50 px-3 py-2">
      <div className="text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">{label}</div>
      <div className={`mt-0.5 font-display text-lg font-bold ${c}`}>{value}</div>
    </div>
  );
}

function OfflineNote({ what }: { what: string }) {
  return (
    <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5 text-[11px] text-slate-400">
      The {what} are unavailable. Start Lighthouse (and Postgres) to see live data.
    </p>
  );
}

export function LighthouseControl() {
  const [models, setModels] = useState<ModelInfo[] | null>(null);
  const [audit, setAudit] = useState<AuditEntry[] | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [guardrails, setGuardrails] = useState<GuardrailInfo[] | null>(null);
  const [agentId, setAgentId] = useState("navigator-default");
  const [ks, setKs] = useState<KillSwitchState | null>(null);
  const [busy, setBusy] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const { toast } = useToast();

  useEffect(() => {
    let alive = true;
    (async () => {
      const [reg, aud, met, gr] = await Promise.all([
        getJson<{ models: ModelInfo[] }>("/api/registry"),
        getJson<{ entries: AuditEntry[] }>("/api/audit"),
        getJson<MetricsResponse>("/api/metrics"),
        getJson<{ guardrails: GuardrailInfo[] }>("/api/guardrails"),
      ]);
      if (!alive) return;
      setModels(reg?.models ?? []);
      setAudit(aud?.entries ?? null);
      setMetrics(met);
      setGuardrails(gr?.guardrails ?? null);
    })();
    return () => {
      alive = false;
    };
  }, []);

  const loadKs = useCallback(async (id: string) => {
    setKs(await getJson<KillSwitchState>(`/api/killswitch/${encodeURIComponent(id)}`));
  }, []);

  useEffect(() => {
    loadKs(agentId);
  }, [agentId, loadKs]);

  async function act(action: "trip" | "reset") {
    setBusy(true);
    setSwitchError(null);
    try {
      const r = await fetch("/api/killswitch", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ agent_id: agentId, action, reason: "operator action from console" }),
      });
      if (!r.ok) {
        setSwitchError(`Request failed (${r.status})`);
        toast("error", `Kill switch ${action} failed (${r.status}).`);
      } else if (action === "trip") {
        toast("info", `Kill switch tripped. ${agentId} is halted.`);
      } else {
        toast("success", `Kill switch reset. ${agentId} is active.`);
      }
      await loadKs(agentId);
    } catch {
      setSwitchError("Could not reach the Lighthouse service.");
      toast("error", "Could not reach the Lighthouse service.");
    } finally {
      setBusy(false);
    }
  }

  const registry = models && models.length > 0 ? models : DEMO_MODELS;
  const registryLive = Boolean(models && models.length > 0);
  const tripped = ks?.tripped ?? null;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Lighthouse</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Control Plane</span>
        <div className="flex-1" />
        <div className="flex items-center gap-1.5 text-xs text-emerald-600">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
          All Systems Operational
        </div>
      </header>

      <div className="flex flex-col gap-5 p-6">
        {/* Row 1 */}
        <div className="flex flex-wrap gap-4">
          {/* Kill switch (live state) */}
          <Card className="min-w-[280px] flex-1">
            <div className="mb-4 flex items-center justify-between">
              <CardTitle title="Agent Kill Switch" sub="Redis-backed emergency halt" />
              <span className="rounded border border-green-200 bg-green-50 px-3 py-1 text-[11px] font-semibold text-emerald-600">ARMED</span>
            </div>

            <div className="mb-3 flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5">
              <label htmlFor="agent" className="sr-only">
                Agent id
              </label>
              <input
                id="agent"
                value={agentId}
                onChange={(e) => setAgentId(e.target.value)}
                className="min-w-0 flex-1 rounded border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              />
              <button onClick={() => act("trip")} disabled={busy} className="rounded bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 focus-visible:ring-2 focus-visible:ring-red-600 disabled:opacity-40">
                Trip
              </button>
              <button onClick={() => act("reset")} disabled={busy} className="rounded border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40">
                Reset
              </button>
            </div>

            <div className={`flex items-center justify-between rounded-md px-3 py-2.5 ${tripped ? "bg-red-50" : "bg-slate-50"}`}>
              <div className="min-w-0">
                <div className="truncate font-mono text-[13px] font-medium text-slate-900">{agentId}</div>
                <div className="text-[11px] text-slate-400">{tripped ? (ks?.reason ?? "halted") : "no halt in effect"}</div>
              </div>
              <div className="flex flex-shrink-0 items-center gap-1.5">
                <span className={`h-1.5 w-1.5 rounded-full ${tripped === null ? "bg-slate-300" : tripped ? "bg-red-600" : "bg-emerald-600"}`} />
                <span className={`text-[11px] font-medium ${tripped === null ? "text-slate-400" : tripped ? "text-red-600" : "text-emerald-600"}`}>
                  {tripped === null ? "Unknown" : tripped ? "Halted" : "Active"}
                </span>
              </div>
            </div>
            {switchError && <p className="mt-2 text-[11px] text-red-600">{switchError}</p>}
          </Card>

          {/* Token economics (live metrics) */}
          <Card className="min-w-[280px] flex-1">
            <div className="mb-4 flex items-center justify-between">
              <CardTitle title="Token Economics" sub="Cost-aware model routing" />
              <LivePill live={Boolean(metrics)} />
            </div>
            {metrics ? (
              <div className="flex flex-col gap-3">
                <div className="flex flex-wrap gap-2">
                  <Stat label="Requests" value={String(metrics.total_requests)} />
                  <Stat label="Allowed" value={String(metrics.by_decision.allow ?? 0)} tone="emerald" />
                  <Stat label="Stopped" value={String((metrics.by_decision.block ?? 0) + (metrics.by_decision.quarantine ?? 0) + (metrics.by_decision.halt ?? 0))} tone="red" />
                  <Stat label="PII masked" value={String(metrics.pii_redacted_total)} />
                </div>
                <div className="mt-1 flex flex-col gap-2">
                  <div className="text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Model routing</div>
                  {metrics.by_model.length === 0 && <div className="text-xs text-slate-400">No inference recorded yet.</div>}
                  {metrics.by_model.map((m) => (
                    <div key={m.model_id}>
                      <div className="mb-1 flex items-center justify-between text-xs">
                        <span className="font-mono text-slate-600">{m.model_id}</span>
                        <span className="text-slate-500 tabular-nums">
                          {Math.round(m.share * 100)}% · ${metrics.cost_rates[m.model_id] ?? 0}/1k
                        </span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
                        <div className="h-full rounded-full bg-amber-600" style={{ width: `${Math.round(m.share * 100)}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <OfflineNote what="metrics" />
            )}
          </Card>
        </div>

        {/* Row 2 */}
        <div className="flex flex-wrap gap-4">
          {/* Guardrails (live catalog) */}
          <Card className="min-w-[280px] flex-1">
            <div className="flex items-center justify-between">
              <CardTitle title="CISO Guardrails" sub="Pre-inference and post-inference safety checks" />
              <LivePill live={Boolean(guardrails && guardrails.length > 0)} />
            </div>
            <div className="mt-4 flex flex-col gap-2">
              {guardrails && guardrails.length > 0 ? (
                guardrails.map((g) => (
                  <div key={g.name} className="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      {CHECK}
                      <div>
                        <div className="text-[13px] text-slate-900">{g.name}</div>
                        <div className="text-[10px] text-slate-400">
                          {g.stage} · {g.rules} rule{g.rules === 1 ? "" : "s"}
                          {g.entities && g.entities.length > 0 ? ` · ${g.entities.join(", ")}` : ""}
                        </div>
                      </div>
                    </div>
                    <span className={`text-[11px] font-medium capitalize ${ACTION_CLASS[g.action] ?? "text-slate-500"}`}>{g.action}</span>
                  </div>
                ))
              ) : (
                <OfflineNote what="guardrails" />
              )}
            </div>
          </Card>

          {/* E-23 registry (live) */}
          <Card className="min-w-[280px] flex-1">
            <div className="flex items-center justify-between">
              <CardTitle title="OSFI E-23 Model Registry" />
              <LivePill live={registryLive} />
            </div>
            <div className="mb-4 mt-0.5 text-xs text-slate-500">Registered models under model-risk management</div>
            <div className="flex flex-col gap-2">
              {registry.map((m) => (
                <div key={m.model_id} className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <div className="mb-1.5 flex items-center justify-between">
                    <div className="font-mono text-[13px] font-semibold text-slate-900">{m.model_id}</div>
                    <span className="rounded bg-green-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-600">Registered</span>
                  </div>
                  <div className="text-[11px] leading-relaxed text-slate-500">
                    Tier {m.risk_tier} · Owner: {m.owner}
                    <br />
                    {m.purpose}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>

        {/* Audit trail (live) */}
        <Card>
          <div className="mb-3.5 flex items-center justify-between">
            <CardTitle title="Audit Trail" sub="End-to-end trace_id log" />
            <LivePill live={Boolean(audit && audit.length > 0)} />
          </div>
          <div className="flex flex-col text-xs">
            {audit && audit.length > 0 ? (
              audit.map((a, i) => (
                <div key={`${a.trace_id}-${i}`} className={`flex flex-wrap items-center gap-3 py-2.5 ${i < audit.length - 1 ? "border-b border-slate-100" : ""}`}>
                  <span className="min-w-[200px] break-all font-mono text-[11px] text-slate-600">{a.trace_id}</span>
                  <span className="min-w-[90px] text-slate-500">{a.agent_id}</span>
                  <span className="min-w-[80px] font-mono text-[10px] text-slate-400">{a.model_id ?? "-"}</span>
                  <span className={`min-w-[72px] rounded px-2 py-0.5 text-center text-[10px] font-medium capitalize ${DECISION_CLASS[a.policy_decision] ?? "bg-slate-100 text-slate-600"}`}>
                    {a.policy_decision}
                  </span>
                  <span className="text-[11px] text-slate-400">{fmtTime(a.created_at)}</span>
                </div>
              ))
            ) : (
              <div className="py-6 text-center text-[11px] text-slate-400">
                {audit === null
                  ? "Audit log unavailable. Is Lighthouse running?"
                  : "No control-plane activity yet. Run an agent or an ask to populate the trail."}
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
