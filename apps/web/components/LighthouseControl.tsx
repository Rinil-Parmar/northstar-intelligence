"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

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

// What each policy decision means, in plain words, with its colour. Shared by the legend and the
// audit badges so an operator never has to guess what "quarantine" or "halt" implies.
const DECISIONS: { key: string; label: string; meaning: string; badge: string; dot: string }[] = [
  { key: "allow", label: "Allowed", meaning: "Passed every safety check; the model answered.", badge: "bg-green-50 text-emerald-700", dot: "bg-emerald-500" },
  { key: "block", label: "Blocked", meaning: "Refused before the model ran, e.g. a prompt-injection attempt.", badge: "bg-red-50 text-red-700", dot: "bg-red-500" },
  { key: "quarantine", label: "Quarantined", meaning: "Flagged and held back for a human to review.", badge: "bg-amber-50 text-amber-700", dot: "bg-amber-500" },
  { key: "halt", label: "Halted", meaning: "Stopped by the agent kill switch.", badge: "bg-red-50 text-red-700", dot: "bg-red-500" },
];
const DECISION_BY_KEY = Object.fromEntries(DECISIONS.map((d) => [d.key, d]));

const ACTION_LABEL: Record<string, string> = {
  block: "Blocks the request",
  quarantine: "Holds for review",
  allow: "Allows",
};

const STAGE_LABEL: Record<string, string> = {
  input: "Before the model",
  output: "After the model",
};

// Agents that actually route through Lighthouse today. The picker also learns any agent id seen in
// the live audit trail, and "Other" lets an operator target one by hand.
const KNOWN_AGENTS = ["navigator-default", "navigator-ui"];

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

function Info({ text }: { text: string }) {
  return (
    <span
      title={text}
      aria-label={text}
      className="ml-1 inline-flex h-3.5 w-3.5 cursor-help select-none items-center justify-center rounded-full border border-slate-300 text-[9px] font-bold text-slate-400 align-middle"
    >
      i
    </span>
  );
}

function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-slate-200 bg-white p-5 ${className}`}>{children}</div>;
}

function CardTitle({ title, sub, info }: { title: string; sub?: string; info?: string }) {
  return (
    <div>
      <div className="font-display text-[15px] font-semibold text-slate-900">
        {title}
        {info && <Info text={info} />}
      </div>
      {sub && <div className="mt-0.5 text-[11px] text-slate-500">{sub}</div>}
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
    <div className="min-w-[80px] flex-1 rounded-md bg-slate-50 px-3 py-2">
      <div className="text-[11px] font-medium uppercase tracking-[0.4px] text-slate-400">{label}</div>
      <div className={`mt-0.5 font-display text-lg font-bold tabular-nums ${c}`}>{value}</div>
    </div>
  );
}

function OfflineNote({ what }: { what: string }) {
  return (
    <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5 text-[12px] text-slate-400">
      The {what} are unavailable. Start Lighthouse (and Postgres) to see live data.
    </p>
  );
}

export function LighthouseControl() {
  const router = useRouter();
  const [models, setModels] = useState<ModelInfo[] | null>(null);
  const [audit, setAudit] = useState<AuditEntry[] | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [guardrails, setGuardrails] = useState<GuardrailInfo[] | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [agentId, setAgentId] = useState("navigator-default");
  const [customAgent, setCustomAgent] = useState(false);
  const [ks, setKs] = useState<KillSwitchState | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const [auditFilter, setAuditFilter] = useState<"all" | "stopped">("all");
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
      setLoaded(true);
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
    setConfirming(false);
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

  const agentOptions = useMemo(
    () => Array.from(new Set([...KNOWN_AGENTS, ...(audit?.map((a) => a.agent_id) ?? [])])).filter(Boolean),
    [audit],
  );

  // Honest health: derive it from which control-plane signals actually answered, not a hardcoded label.
  const health = useMemo(() => {
    if (!loaded) return { label: "Checking...", dot: "bg-slate-300", text: "text-slate-400" };
    const up = [metrics !== null, guardrails !== null, audit !== null].filter(Boolean).length;
    if (up === 0) return { label: "Control plane offline", dot: "bg-red-500", text: "text-red-600" };
    if (up < 3) return { label: "Degraded: some signals unavailable", dot: "bg-amber-500", text: "text-amber-600" };
    return { label: "All systems operational", dot: "bg-emerald-500", text: "text-emerald-600" };
  }, [loaded, metrics, guardrails, audit]);

  // Cost posture: no per-request token counts exist yet (that lands with budget accounting), so we
  // report routing efficiency honestly instead of inventing a dollar total.
  const routing = useMemo(() => {
    if (!metrics || metrics.by_model.length === 0) return null;
    const rate = (id: string) => metrics.cost_rates[id] ?? 0;
    const cheapest = Math.min(...metrics.by_model.map((m) => rate(m.model_id)));
    const cheaperShare = metrics.by_model
      .filter((m) => rate(m.model_id) <= cheapest)
      .reduce((s, m) => s + m.share, 0);
    const mixed = new Set(metrics.by_model.map((m) => rate(m.model_id))).size > 1;
    return { cheaperShare, mixed };
  }, [metrics]);

  const shownAudit = useMemo(() => {
    if (!audit) return null;
    return auditFilter === "stopped" ? audit.filter((a) => a.policy_decision !== "allow") : audit;
  }, [audit, auditFilter]);

  const stoppedCount = metrics
    ? (metrics.by_decision.block ?? 0) + (metrics.by_decision.quarantine ?? 0) + (metrics.by_decision.halt ?? 0)
    : 0;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Lighthouse</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Control Plane</span>
        <span className="text-[11px] text-slate-400">The safety and cost gate every AI request passes through</span>
        <div className="flex-1" />
        <div className={`flex items-center gap-1.5 text-xs font-medium ${health.text}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${health.dot}`} />
          {health.label}
        </div>
      </header>

      <div className="flex flex-col gap-5 p-6">
        {/* What am I looking at + decision legend */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="mb-2.5 text-[12px] text-slate-600">
            Every request from Navigator runs through Lighthouse: it checks the request, picks a model, records the
            outcome, and can be stopped instantly. Each request ends in one of four outcomes:
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {DECISIONS.map((d) => (
              <div key={d.key} className="flex items-center gap-1.5">
                <span className={`h-2 w-2 flex-shrink-0 rounded-full ${d.dot}`} />
                <span className="text-[12px] font-semibold text-slate-800">{d.label}</span>
                <span className="text-[11px] text-slate-500">{d.meaning}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Row 1 */}
        <div className="flex flex-wrap gap-4">
          {/* Kill switch (live state) */}
          <Card className="min-w-[300px] flex-1">
            <div className="mb-3 flex items-center justify-between">
              <CardTitle
                title="Emergency Stop"
                sub="Agent Kill Switch, Redis-backed"
                info="Instantly halts one AI agent. New and in-flight requests to it are refused until an operator resets it. Use it if an agent misbehaves."
              />
              <span className="rounded border border-green-200 bg-green-50 px-3 py-1 text-[11px] font-semibold text-emerald-600">ARMED</span>
            </div>

            <label htmlFor="agent" className="mb-1 block text-[11px] font-medium text-slate-500">
              Agent
            </label>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              {customAgent ? (
                <input
                  id="agent"
                  value={agentId}
                  onChange={(e) => setAgentId(e.target.value)}
                  placeholder="agent id"
                  className="min-w-0 flex-1 rounded border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                />
              ) : (
                <select
                  id="agent"
                  value={agentId}
                  onChange={(e) => {
                    if (e.target.value === "__other__") {
                      setCustomAgent(true);
                      setAgentId("");
                    } else {
                      setAgentId(e.target.value);
                    }
                  }}
                  className="min-w-0 flex-1 rounded border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                >
                  {agentOptions.map((a) => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                  <option value="__other__">Other...</option>
                </select>
              )}
            </div>

            <div className={`flex items-center justify-between rounded-md px-3 py-2.5 ${tripped ? "bg-red-50" : "bg-slate-50"}`}>
              <div className="min-w-0">
                <div className="truncate font-mono text-[13px] font-medium text-slate-900">{agentId || "(none)"}</div>
                <div className="text-[11px] text-slate-400">{tripped ? (ks?.reason ?? "halted") : "no halt in effect"}</div>
              </div>
              <div className="flex flex-shrink-0 items-center gap-1.5">
                <span className={`h-1.5 w-1.5 rounded-full ${tripped === null ? "bg-slate-300" : tripped ? "bg-red-600" : "bg-emerald-600"}`} />
                <span className={`text-[11px] font-medium ${tripped === null ? "text-slate-400" : tripped ? "text-red-600" : "text-emerald-600"}`}>
                  {tripped === null ? "Unknown" : tripped ? "Halted" : "Active"}
                </span>
              </div>
            </div>

            {/* Trip is destructive, so it asks first. Reset re-enables, no confirm needed. */}
            {confirming ? (
              <div className="mt-3 rounded-md border border-red-200 bg-red-50 p-3">
                <div className="text-[12px] font-medium text-red-700">
                  Halt <span className="font-mono">{agentId}</span>?
                </div>
                <div className="mt-0.5 text-[11px] text-red-600">
                  New and in-flight requests to this agent are refused until you reset it.
                </div>
                <div className="mt-2.5 flex gap-2">
                  <button onClick={() => act("trip")} disabled={busy} className="rounded bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 focus-visible:ring-2 focus-visible:ring-red-600 disabled:opacity-40">
                    Confirm halt
                  </button>
                  <button onClick={() => setConfirming(false)} disabled={busy} className="rounded border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100">
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="mt-3 flex gap-2">
                <button
                  onClick={() => setConfirming(true)}
                  disabled={busy || !agentId || tripped === true}
                  className="rounded bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 focus-visible:ring-2 focus-visible:ring-red-600 disabled:opacity-40"
                >
                  Trip kill switch
                </button>
                <button
                  onClick={() => act("reset")}
                  disabled={busy || !agentId || tripped === false}
                  className="rounded border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40"
                >
                  Reset
                </button>
              </div>
            )}
            {switchError && <p className="mt-2 text-[11px] text-red-600">{switchError}</p>}
          </Card>

          {/* Token economics (live metrics) */}
          <Card className="min-w-[300px] flex-1">
            <div className="mb-4 flex items-center justify-between">
              <CardTitle
                title="Model Cost & Routing"
                sub="Token Economics"
                info="Which model handled each request and its price, so cheaper models take routine work and expensive ones are reserved for hard cases."
              />
              <LivePill live={Boolean(metrics)} />
            </div>
            {metrics ? (
              <div className="flex flex-col gap-3">
                <div className="flex flex-wrap gap-2">
                  <Stat label="Requests" value={String(metrics.total_requests)} />
                  <Stat label="Allowed" value={String(metrics.by_decision.allow ?? 0)} tone="emerald" />
                  <Stat label="Stopped" value={String(stoppedCount)} tone="red" />
                  <Stat label="PII masked" value={String(metrics.pii_redacted_total)} />
                </div>
                <div className="mt-1 flex flex-col gap-2">
                  <div className="flex items-center justify-between">
                    <div className="text-[11px] font-medium uppercase tracking-[0.4px] text-slate-400">Model routing</div>
                    {routing && routing.mixed && (
                      <div className="text-[11px] text-slate-500">
                        <span className="font-semibold text-emerald-600 tabular-nums">{Math.round(routing.cheaperShare * 100)}%</span> on the lower-cost model
                      </div>
                    )}
                  </div>
                  {metrics.by_model.length === 0 && <div className="text-xs text-slate-400">No inference recorded yet.</div>}
                  {metrics.by_model.map((m) => (
                    <div key={m.model_id}>
                      <div className="mb-1 flex items-center justify-between text-xs">
                        <span className="font-mono text-slate-600">{m.model_id}</span>
                        <span className="text-slate-500 tabular-nums">
                          {Math.round(m.share * 100)}% · ${metrics.cost_rates[m.model_id] ?? 0}/1k tokens
                        </span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
                        <div className="h-full rounded-full bg-amber-500" style={{ width: `${Math.round(m.share * 100)}%` }} />
                      </div>
                    </div>
                  ))}
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Rates are list price per 1,000 tokens. Actual spend and budgets arrive with token accounting.
                  </p>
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
          <Card className="min-w-[300px] flex-1">
            <div className="flex items-center justify-between">
              <CardTitle
                title="Safety Guardrails"
                sub="CISO pre- and post-inference checks"
                info="Automatic checks on every model call. Checks before the model catch prompt injection and PII; checks after it catch leaks in the answer."
              />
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
                        <div className="text-[11px] text-slate-400">
                          {STAGE_LABEL[g.stage] ?? g.stage} · {g.rules} rule{g.rules === 1 ? "" : "s"}
                          {g.entities && g.entities.length > 0 ? ` · ${g.entities.join(", ")}` : ""}
                        </div>
                      </div>
                    </div>
                    <span className="rounded bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                      {ACTION_LABEL[g.action] ?? g.action}
                    </span>
                  </div>
                ))
              ) : (
                <OfflineNote what="guardrails" />
              )}
            </div>
          </Card>

          {/* E-23 registry (live) */}
          <Card className="min-w-[300px] flex-1">
            <div className="flex items-center justify-between">
              <CardTitle
                title="Model Registry"
                sub="OSFI E-23 model-risk management"
                info="Every model in production is registered with an owner and a risk tier, as the regulator requires. Tier 1 is the highest risk."
              />
              <LivePill live={registryLive} />
            </div>
            <div className="mb-4 mt-0.5 text-[11px] text-slate-500">Registered models under model-risk management</div>
            <div className="flex flex-col gap-2">
              {registry.map((m) => (
                <div key={m.model_id} className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <div className="mb-1.5 flex items-center justify-between">
                    <div className="font-mono text-[13px] font-semibold text-slate-900">{m.model_id}</div>
                    <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${m.risk_tier === 1 ? "bg-amber-50 text-amber-700" : "bg-green-50 text-emerald-600"}`}>
                      Tier {m.risk_tier}
                    </span>
                  </div>
                  <div className="text-[11px] leading-relaxed text-slate-500">
                    Owner: {m.owner}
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
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <CardTitle title="Activity Log" sub="Every request, end to end, keyed by trace_id" info="One row per request across all pillars. Click a row to replay the full journey in the Observability Trace Explorer." />
            <div className="flex items-center gap-2">
              <div className="inline-flex rounded-md border border-slate-200 p-0.5 text-[11px] font-medium">
                {(["all", "stopped"] as const).map((f) => (
                  <button
                    key={f}
                    onClick={() => setAuditFilter(f)}
                    aria-pressed={auditFilter === f}
                    className={`rounded px-2.5 py-1 ${auditFilter === f ? "bg-slate-800 text-white" : "text-slate-500 hover:text-slate-700"}`}
                  >
                    {f === "all" ? "All" : "Stopped only"}
                  </button>
                ))}
              </div>
              <LivePill live={Boolean(audit && audit.length > 0)} />
            </div>
          </div>

          {shownAudit && shownAudit.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] border-separate border-spacing-0 text-xs">
                <thead>
                  <tr className="text-[10px] uppercase tracking-[0.4px] text-slate-400">
                    <th className="border-b border-slate-200 px-2 py-2 text-left font-semibold">Request (trace)</th>
                    <th className="border-b border-slate-200 px-2 py-2 text-left font-semibold">Agent</th>
                    <th className="border-b border-slate-200 px-2 py-2 text-left font-semibold">Model</th>
                    <th className="border-b border-slate-200 px-2 py-2 text-left font-semibold">Outcome</th>
                    <th className="border-b border-slate-200 px-2 py-2 text-right font-semibold">Time</th>
                  </tr>
                </thead>
                <tbody>
                  {shownAudit.map((a, i) => {
                    const d = DECISION_BY_KEY[a.policy_decision];
                    return (
                      <tr key={`${a.trace_id}-${i}`} className="hover:bg-slate-50">
                        <td className="border-b border-slate-100 px-2 py-2">
                          <button
                            onClick={() => router.push(`/observability?trace=${encodeURIComponent(a.trace_id)}`)}
                            title="Open this request in the Trace Explorer"
                            className="max-w-[220px] truncate font-mono text-[11px] text-blue-600 hover:underline"
                          >
                            {a.trace_id}
                          </button>
                        </td>
                        <td className="border-b border-slate-100 px-2 py-2 text-slate-600">{a.agent_id}</td>
                        <td className="border-b border-slate-100 px-2 py-2 font-mono text-[11px] text-slate-400">{a.model_id ?? "-"}</td>
                        <td className="border-b border-slate-100 px-2 py-2">
                          <span className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-[11px] font-medium ${d?.badge ?? "bg-slate-100 text-slate-600"}`}>
                            <span className={`h-1.5 w-1.5 rounded-full ${d?.dot ?? "bg-slate-400"}`} />
                            {d?.label ?? a.policy_decision}
                          </span>
                        </td>
                        <td className="border-b border-slate-100 px-2 py-2 text-right text-[11px] text-slate-400 tabular-nums">{fmtTime(a.created_at)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="py-6 text-center text-[12px] text-slate-400">
              {audit === null
                ? "Audit log unavailable. Is Lighthouse running?"
                : auditFilter === "stopped"
                  ? "No stopped requests. Every recorded request passed its checks."
                  : "No control-plane activity yet. Run an agent or an ask to populate the log."}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
