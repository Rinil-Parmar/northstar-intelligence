"use client";

import { useEffect, useState } from "react";

import type { ModelInfo } from "@/lib/types";

const CHECK = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#059669" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
    <path d="M3 8.5l3 3 7-7" />
  </svg>
);
const WARN = (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#D97706" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
    <path d="M8 4v4M8 10.5v.5" />
  </svg>
);

const GUARDRAILS = [
  { label: "PII Detection (Presidio)", state: "Enforced", ok: true },
  { label: "Canadian SIN Masking", state: "Enforced", ok: true },
  { label: "Prompt Injection Guard", state: "Enforced", ok: true },
  { label: "Output Hallucination Check", state: "Enforced", ok: true },
  { label: "Bias Fairness Audit", state: "Review", ok: false },
];

const MODELS_ROUTING = [
  { name: "Claude Opus 4", share: "12% of queries" },
  { name: "Claude Sonnet 4", share: "64% of queries" },
  { name: "Claude Haiku 4", share: "24% of queries" },
];

const AUDIT = [
  { trace: "ns-nav-cr-20261218-0932", agent: "Credit Risk", status: "Approved", who: "R. Parmar · 09:32 EST" },
  { trace: "ns-nav-mv-20261218-0847", agent: "Market Vol", status: "Pending", who: "S. Chen · 08:47 EST" },
  { trace: "ns-nav-aml-20261218-0812", agent: "AML Screen", status: "Approved", who: "M. Khalil · 08:12 EST" },
  { trace: "ns-nav-mf-20261217-1645", agent: "Forecast", status: "Killed", who: "System · 16:45 EST" },
];

const AUDIT_CLASS: Record<string, string> = {
  Approved: "bg-green-50 text-emerald-600",
  Pending: "bg-amber-50 text-amber-600",
  Killed: "bg-red-50 text-red-600",
};

const DEMO_AGENTS = [
  { name: "Credit Risk Agent", meta: "Last invoked 2h ago", halted: false },
  { name: "Compliance Checker", meta: "Last invoked 1h ago", halted: false },
  { name: "Market Forecaster", meta: "Killed 45m ago — policy drift", halted: true },
];

const DEMO_MODELS: { model_id: string; owner: string; risk_tier: number; purpose: string }[] = [
  { model_id: "credit-risk-scorer", owner: "Risk Analytics", risk_tier: 1, purpose: "Commercial credit scoring" },
  { model_id: "aml-screening-model", owner: "Financial Crime", risk_tier: 1, purpose: "Transaction screening" },
  { model_id: "market-forecaster", owner: "Capital Markets", risk_tier: 2, purpose: "Volatility forecasting" },
];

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

export function LighthouseControl() {
  const [models, setModels] = useState<ModelInfo[] | null>(null);
  const [agentId, setAgentId] = useState("navigator-default");
  const [tripped, setTripped] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const r = await fetch("/api/registry", { cache: "no-store" });
        const d = await r.json();
        if (alive) setModels(d.models ?? []);
      } catch {
        if (alive) setModels([]);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  async function act(action: "trip" | "reset") {
    setBusy(true);
    setSwitchError(null);
    try {
      const r = await fetch("/api/killswitch", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ agent_id: agentId, action, reason: "operator action from console" }),
      });
      const d = await r.json();
      if (!r.ok) setSwitchError(`Request failed (${r.status})`);
      else setTripped(d.tripped);
    } catch {
      setSwitchError("Could not reach the Lighthouse service.");
    } finally {
      setBusy(false);
    }
  }

  const registry = models && models.length > 0 ? models : DEMO_MODELS;
  const registryLive = Boolean(models && models.length > 0);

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
          {/* Kill switch */}
          <Card className="min-w-[280px] flex-1">
            <div className="mb-4 flex items-center justify-between">
              <CardTitle title="Agent Kill Switch" sub="Redis-backed emergency halt" />
              <span className="rounded border border-green-200 bg-green-50 px-3 py-1 text-[11px] font-semibold text-emerald-600">ARMED</span>
            </div>

            {/* Live control */}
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
              <button onClick={() => act("trip")} disabled={busy} className="rounded bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-40">
                Trip
              </button>
              <button onClick={() => act("reset")} disabled={busy} className="rounded border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-40">
                Reset
              </button>
              {tripped !== null && (
                <span className={`rounded px-2 py-0.5 text-[11px] font-semibold ${tripped ? "bg-red-50 text-red-600" : "bg-green-50 text-emerald-600"}`}>
                  {tripped ? "Halted" : "Clear"}
                </span>
              )}
              {switchError && <span className="text-[11px] text-red-600">{switchError}</span>}
            </div>

            <div className="flex flex-col gap-2.5">
              {DEMO_AGENTS.map((a) => (
                <div key={a.name} className={`flex items-center justify-between rounded-md px-3 py-2.5 ${a.halted ? "bg-red-50" : "bg-slate-50"}`}>
                  <div>
                    <div className="text-[13px] font-medium text-slate-900">{a.name}</div>
                    <div className="text-[11px] text-slate-400">{a.meta}</div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className={`h-1.5 w-1.5 rounded-full ${a.halted ? "bg-red-600" : "bg-emerald-600"}`} />
                    <span className={`text-[11px] font-medium ${a.halted ? "text-red-600" : "text-emerald-600"}`}>{a.halted ? "Halted" : "Active"}</span>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          {/* Token economics */}
          <Card className="min-w-[280px] flex-1">
            <div className="mb-4">
              <CardTitle title="Token Economics" sub="Cost-aware model routing" />
            </div>
            <div className="flex flex-col gap-3">
              <div>
                <div className="mb-1 flex items-center justify-between">
                  <span className="text-xs text-slate-600">Daily Budget</span>
                  <span className="text-xs font-semibold text-slate-900">$842 / $1,200</span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
                  <div className="h-full w-[70%] rounded-full bg-amber-600" />
                </div>
              </div>
              <div className="mt-1 flex flex-wrap gap-2">
                <div className="min-w-[110px] flex-1 rounded-md bg-amber-50 px-3 py-2.5">
                  <div className="text-[10px] font-medium uppercase tracking-[0.5px] text-amber-600">Avg Cost / Query</div>
                  <div className="mt-1 font-display text-lg font-bold text-slate-900">$0.034</div>
                </div>
                <div className="min-w-[110px] flex-1 rounded-md bg-amber-50 px-3 py-2.5">
                  <div className="text-[10px] font-medium uppercase tracking-[0.5px] text-amber-600">Routing Savings</div>
                  <div className="mt-1 font-display text-lg font-bold text-slate-900">38%</div>
                </div>
              </div>
              <div className="mt-1 flex flex-col gap-1.5">
                {MODELS_ROUTING.map((m) => (
                  <div key={m.name} className="flex items-center justify-between text-xs text-slate-600">
                    <span>{m.name}</span>
                    <span className="font-medium">{m.share}</span>
                  </div>
                ))}
              </div>
            </div>
          </Card>
        </div>

        {/* Row 2 */}
        <div className="flex flex-wrap gap-4">
          {/* Guardrails */}
          <Card className="min-w-[280px] flex-1">
            <CardTitle title="CISO Guardrails" sub="Pre-inference and post-inference safety checks" />
            <div className="mt-4 flex flex-col gap-2">
              {GUARDRAILS.map((g) => (
                <div key={g.label} className={`flex items-center justify-between rounded-md px-3 py-2.5 ${g.ok ? "bg-slate-50" : "bg-amber-50"}`}>
                  <div className="flex items-center gap-2">
                    {g.ok ? CHECK : WARN}
                    <span className="text-[13px] text-slate-900">{g.label}</span>
                  </div>
                  <span className={`text-[11px] font-medium ${g.ok ? "text-emerald-600" : "text-amber-600"}`}>{g.state}</span>
                </div>
              ))}
            </div>
          </Card>

          {/* E-23 registry (live) */}
          <Card className="min-w-[280px] flex-1">
            <div className="flex items-center justify-between">
              <CardTitle title="OSFI E-23 Model Registry" />
              <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${registryLive ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-500"}`}>
                {registryLive ? "live" : "offline"}
              </span>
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

        {/* Audit trail */}
        <Card>
          <div className="mb-3.5 flex items-center justify-between">
            <CardTitle title="Audit Trail" sub="End-to-end trace_id log" />
            <button className="rounded bg-slate-100 px-3.5 py-1.5 text-[11px] font-medium text-slate-600 hover:bg-slate-200">Export CSV</button>
          </div>
          <div className="flex flex-col text-xs">
            {AUDIT.map((a, i) => (
              <div key={a.trace} className={`flex flex-wrap items-center gap-3 py-2.5 ${i < AUDIT.length - 1 ? "border-b border-slate-100" : ""}`}>
                <span className="min-w-[220px] font-mono text-[11px] text-slate-600">{a.trace}</span>
                <span className="min-w-[100px] text-slate-500">{a.agent}</span>
                <span className={`min-w-[60px] rounded px-2 py-0.5 text-center text-[10px] font-medium ${AUDIT_CLASS[a.status]}`}>{a.status}</span>
                <span className="text-[11px] text-slate-400">{a.who}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
