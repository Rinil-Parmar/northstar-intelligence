"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import type { TraceDetailResponse, TraceStepRow, TraceSummary } from "@/lib/types";

type StageState = "ok" | "fail" | "flag" | "skipped" | "idle";

interface Stage {
  key: string;
  label: string;
  pillar: "harbour" | "lighthouse";
  state: StageState;
  hint: string;
}

interface Pipeline {
  kind: "ask" | "retrieve" | "ingest";
  stages: Stage[];
  failIndex: number; // -1 if none
}

const PILLAR_DOT: Record<string, string> = {
  harbour: "bg-teal-500",
  lighthouse: "bg-amber-500",
};

const STATE_RING: Record<StageState, string> = {
  ok: "border-emerald-500 bg-emerald-50 text-emerald-600",
  fail: "border-red-500 bg-red-50 text-red-600",
  flag: "border-amber-500 bg-amber-50 text-amber-600",
  skipped: "border-slate-200 bg-slate-50 text-slate-300",
  idle: "border-slate-200 bg-white text-slate-300",
};

const STATE_LABEL: Record<StageState, string> = {
  ok: "passed",
  fail: "stopped here",
  flag: "flagged",
  skipped: "not reached",
  idle: "",
};

const DECISION_BADGE: Record<string, string> = {
  allow: "bg-emerald-50 text-emerald-600",
  retrieve: "bg-teal-50 text-teal-600",
  block: "bg-red-50 text-red-600",
  halt: "bg-red-50 text-red-600",
  reject: "bg-red-50 text-red-600",
  quarantine: "bg-amber-50 text-amber-600",
};

function relTime(iso: string | null): string {
  if (!iso) return "-";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "-";
  const s = Math.round((Date.now() - t) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

function Check() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 8.5l3 3 7-7" />
    </svg>
  );
}
function Cross() {
  return (
    <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M4 4l8 8M12 4l-8 8" />
    </svg>
  );
}
function Dot() {
  return <span className="h-1.5 w-1.5 rounded-full bg-current" />;
}

function stageIcon(state: StageState) {
  if (state === "ok") return <Check />;
  if (state === "fail") return <Cross />;
  if (state === "flag") return <span className="font-display text-sm font-bold">!</span>;
  return <Dot />;
}

// Reconstruct the governed pipeline from a trace's audit rows. Stages the request never
// reached are marked "not reached" (skipped), never shown as passed.
function derivePipeline(rows: TraceStepRow[]): Pipeline {
  const lh = rows.filter((r) => r.pillar === "lighthouse");
  const hb = rows.filter((r) => r.pillar === "harbour");
  const retrieveRow = hb.find((r) => r.policy_decision === "retrieve");
  const ingestRow = hb.find((r) => r.policy_decision === "allow" || r.policy_decision === "reject");
  const lhRow = lh[lh.length - 1];

  const firstFail = (stages: Stage[]) => stages.findIndex((s) => s.state === "fail" || s.state === "flag");

  if (lhRow) {
    const d = lhRow.policy_decision;
    const detail = (lhRow.detail ?? "").toLowerCase();
    const isOutput = detail.includes("output");
    const model = lhRow.model_id ?? "model";

    let ks: StageState = "ok";
    let input: StageState = "ok";
    let modelS: StageState = "ok";
    let output: StageState = "ok";

    if (d === "halt") {
      ks = "fail";
      input = modelS = output = "skipped";
    } else if (d === "quarantine") {
      input = "flag";
      modelS = output = "skipped";
    } else if (d === "block") {
      if (isOutput) {
        output = "fail";
      } else {
        input = "fail";
        modelS = output = "skipped";
      }
    }

    const stages: Stage[] = [
      {
        key: "retrieve",
        label: "Retrieve",
        pillar: "harbour",
        state: retrieveRow ? "ok" : "skipped",
        hint: retrieveRow ? retrieveRow.detail ?? "context fetched from the catalog" : "no retrieve recorded in this trace",
      },
      { key: "killswitch", label: "Kill Switch", pillar: "lighthouse", state: ks, hint: ks === "fail" ? lhRow.detail ?? "agent halted by the kill switch" : "no halt in effect" },
      { key: "input", label: "Input Guardrail", pillar: "lighthouse", state: input, hint: input === "fail" ? lhRow.detail ?? "blocked before the model" : input === "flag" ? lhRow.detail ?? "flagged for quarantine" : input === "skipped" ? "not reached" : "prompt scanned, clean" },
      { key: "model", label: "Model", pillar: "lighthouse", state: modelS, hint: modelS === "skipped" ? "not reached" : `routed to ${model}` },
      { key: "output", label: "Output Guardrail", pillar: "lighthouse", state: output, hint: output === "fail" ? lhRow.detail ?? "raw PII in the output, blocked" : output === "skipped" ? "not reached" : "output scanned, clean" },
      { key: "decision", label: "Decision", pillar: "lighthouse", state: d === "allow" ? "ok" : d === "quarantine" ? "flag" : "fail", hint: `policy decision: ${d}` },
    ];
    return { kind: "ask", stages, failIndex: firstFail(stages) };
  }

  if (retrieveRow) {
    const stages: Stage[] = [
      { key: "retrieve", label: "Retrieve", pillar: "harbour", state: "ok", hint: retrieveRow.detail ?? "context fetched" },
      { key: "killswitch", label: "Kill Switch", pillar: "lighthouse", state: "skipped", hint: "no inference in this trace" },
      { key: "input", label: "Input Guardrail", pillar: "lighthouse", state: "skipped", hint: "no inference in this trace" },
      { key: "model", label: "Model", pillar: "lighthouse", state: "skipped", hint: "no inference in this trace" },
      { key: "decision", label: "Decision", pillar: "lighthouse", state: "skipped", hint: "retrieve only" },
    ];
    return { kind: "retrieve", stages, failIndex: -1 };
  }

  // Ingest pipeline (Harbour only).
  const rejected = ingestRow?.policy_decision === "reject";
  const pii = ingestRow?.pii_redacted_count ?? 0;
  const stages: Stage[] = [
    { key: "quality", label: "Quality Gate", pillar: "harbour", state: rejected ? "fail" : "ok", hint: rejected ? ingestRow?.detail ?? "rejected at the quality gate" : "schema, freshness and duplicate checks passed" },
    { key: "pii", label: "PII Vault", pillar: "harbour", state: rejected ? "skipped" : "ok", hint: rejected ? "not reached" : `${pii} PII value${pii === 1 ? "" : "s"} vaulted` },
    { key: "index", label: "Index", pillar: "harbour", state: rejected ? "skipped" : "ok", hint: rejected ? "not reached" : "chunked, embedded and indexed" },
    { key: "result", label: rejected ? "Rejected" : "Registered", pillar: "harbour", state: rejected ? "fail" : "ok", hint: rejected ? "document rejected" : "document registered with lineage" },
  ];
  return { kind: "ingest", stages, failIndex: firstFail(stages) };
}

function TelemetryStrip() {
  const items = [
    { label: "Trace propagation", value: "W3C traceparent", on: true },
    { label: "Cross-pillar trace_id", value: "Harbour + Lighthouse", on: true },
    { label: "OTel span export", value: "via OTLP endpoint", on: false },
    { label: "LLM tracing", value: "Langfuse via LiteLLM", on: false },
  ];
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((it) => (
        <div key={it.label} className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-1.5">
          <span className={`h-1.5 w-1.5 rounded-full ${it.on ? "bg-emerald-500" : "bg-slate-300"}`} />
          <span className="text-[11px] text-slate-500">{it.label}:</span>
          <span className="text-[11px] font-medium text-slate-700">{it.value}</span>
        </div>
      ))}
    </div>
  );
}

export function ObservabilityExplorer() {
  const [traces, setTraces] = useState<TraceSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [rows, setRows] = useState<TraceStepRow[] | null>(null);
  const [query, setQuery] = useState("");
  const [replay, setReplay] = useState(0);
  const [revealed, setRevealed] = useState(0);
  const [activeStage, setActiveStage] = useState<number | null>(null);

  const loadTraces = useCallback(async () => {
    try {
      const r = await fetch("/api/traces", { cache: "no-store" });
      if (r.ok) setTraces(((await r.json()).traces ?? []) as TraceSummary[]);
      else setTraces([]);
    } catch {
      setTraces([]);
    }
  }, []);

  const loadTrace = useCallback(async (id: string) => {
    setSelectedId(id);
    setRows(null);
    setActiveStage(null);
    try {
      const r = await fetch(`/api/traces/${encodeURIComponent(id)}`, { cache: "no-store" });
      const d = (await r.json()) as TraceDetailResponse;
      setRows(d.rows ?? []);
      setReplay((n) => n + 1);
    } catch {
      setRows([]);
    }
  }, []);

  useEffect(() => {
    loadTraces();
  }, [loadTraces]);

  const pipeline = useMemo(() => (rows && rows.length > 0 ? derivePipeline(rows) : null), [rows]);

  // Reveal the stages one by one, so the trace visibly flows through the pipeline.
  useEffect(() => {
    if (!pipeline) return;
    const n = pipeline.stages.length;
    const reduce = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      setRevealed(n);
      setActiveStage(pipeline.failIndex >= 0 ? pipeline.failIndex : n - 1);
      return;
    }
    setRevealed(0);
    let i = 0;
    const timer = setInterval(() => {
      i += 1;
      setRevealed(i);
      if (i >= n) {
        clearInterval(timer);
        setActiveStage(pipeline.failIndex >= 0 ? pipeline.failIndex : n - 1);
      }
    }, 480);
    return () => clearInterval(timer);
  }, [pipeline, replay]);

  const detailRows = useMemo(() => rows ?? [], [rows]);
  const shown = pipeline?.stages ?? [];
  const active = activeStage != null ? shown[activeStage] : undefined;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">Observability</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Trace Explorer</span>
        <div className="flex-1" />
        <TelemetryStrip />
      </header>

      <div className="grid flex-1 grid-cols-[300px_1fr] max-lg:grid-cols-1">
        {/* Left: recent traces + search */}
        <aside className="flex flex-col border-r border-slate-200 bg-white max-lg:border-b max-lg:border-r-0">
          <div className="border-b border-slate-100 p-4">
            <label htmlFor="trace-search" className="sr-only">Find a trace by id</label>
            <div className="flex gap-2">
              <input
                id="trace-search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && query.trim() && loadTrace(query.trim())}
                placeholder="Paste a trace_id"
                className="min-w-0 flex-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-[11px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              />
              <button
                onClick={() => query.trim() && loadTrace(query.trim())}
                className="rounded-md bg-slate-900 px-3 py-1.5 text-[11px] font-medium text-white hover:bg-slate-700"
              >
                Open
              </button>
            </div>
          </div>
          <div className="flex items-center justify-between px-4 py-2.5">
            <span className="text-[10px] font-semibold uppercase tracking-[0.5px] text-slate-400">Recent traces</span>
            <button onClick={loadTraces} className="text-[11px] font-medium text-blue-600 hover:text-blue-800">Refresh</button>
          </div>
          <div className="flex-1 overflow-y-auto">
            {traces === null && <div className="px-4 py-6 text-[12px] text-slate-400">Loading...</div>}
            {traces && traces.length === 0 && (
              <div className="px-4 py-6 text-[12px] text-slate-400">No traces yet. Run an ask or ingest a document, then refresh.</div>
            )}
            {traces?.map((t) => {
              const activeSel = t.trace_id === selectedId;
              return (
                <button
                  key={t.trace_id}
                  onClick={() => loadTrace(t.trace_id)}
                  className={`flex w-full flex-col gap-1 border-b border-slate-100 px-4 py-3 text-left transition-colors ${activeSel ? "bg-blue-50" : "hover:bg-slate-50"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-[11px] text-slate-600">{t.trace_id}</span>
                    <span className={`flex-shrink-0 rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase ${DECISION_BADGE[t.final_decision] ?? "bg-slate-100 text-slate-500"}`}>
                      {t.final_decision}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 text-[10px] text-slate-400">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium capitalize text-slate-500">{t.kind}</span>
                    {t.pillars.map((p) => (
                      <span key={p} className="flex items-center gap-1">
                        <span className={`h-1.5 w-1.5 rounded-full ${PILLAR_DOT[p] ?? "bg-slate-300"}`} />
                        {p}
                      </span>
                    ))}
                    <span className="flex-1" />
                    <span>{relTime(t.last_at)}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </aside>

        {/* Right: the pipeline */}
        <main className="flex flex-col gap-5 overflow-x-hidden p-6">
          {!selectedId && (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 text-center text-slate-400">
              <div className="font-display text-[15px] font-medium text-slate-500">Pick a trace to replay its journey</div>
              <p className="max-w-sm text-[13px]">Every request carries one trace_id across Harbour and Lighthouse. Select a trace to watch it flow through the governed pipeline and see exactly where it stopped.</p>
            </div>
          )}

          {selectedId && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-display text-[15px] font-semibold text-slate-900">
                    {pipeline?.kind === "ingest" ? "Ingestion trace" : pipeline?.kind === "retrieve" ? "Retrieve trace" : "Ask trace"}
                  </div>
                  <div className="mt-0.5 break-all font-mono text-[11px] text-slate-400">{selectedId}</div>
                </div>
                <button
                  onClick={() => setReplay((n) => n + 1)}
                  disabled={!pipeline}
                  className="flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-40"
                >
                  <svg width="13" height="13" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M12 7a5 5 0 11-1.5-3.5M12 1v3h-3" />
                  </svg>
                  Replay
                </button>
              </div>

              {rows === null && <div className="text-[13px] text-slate-400">Loading trace...</div>}
              {rows && rows.length === 0 && <div className="text-[13px] text-slate-400">No audit rows for this trace.</div>}

              {pipeline && (
                <>
                  {/* The animated pipeline */}
                  <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white p-6">
                    <div className="flex min-w-max items-start">
                      {shown.map((st, i) => {
                        const isShown = i < revealed;
                        const connectorFilled = revealed > i; // fill into node i once it is reached
                        const isFail = i === pipeline.failIndex;
                        return (
                          <div key={st.key} className="flex items-start">
                            {i > 0 && (
                              <div className="mt-6 h-0.5 w-10 flex-shrink-0 overflow-hidden rounded-full bg-slate-200 sm:w-14">
                                <div
                                  data-filled={connectorFilled}
                                  className={`ns-connector-fill h-full w-full ${shown[i - 1].state === "fail" || shown[i - 1].state === "flag" ? "bg-red-400" : shown[i - 1].state === "skipped" ? "bg-slate-200" : "bg-emerald-400"} ${connectorFilled && revealed === i ? "ns-connector-flow text-emerald-400" : ""}`}
                                />
                              </div>
                            )}
                            <button
                              onClick={() => isShown && setActiveStage(i)}
                              className="flex w-24 flex-col items-center gap-2 sm:w-28"
                              style={{ visibility: isShown ? "visible" : "hidden" }}
                            >
                              <div className={`${isShown ? (isFail ? "ns-node-fail" : "ns-node") : ""} flex h-12 w-12 items-center justify-center rounded-full border-2 ${STATE_RING[st.state]} ${activeStage === i ? "ring-2 ring-slate-900/10 ring-offset-2" : ""}`}>
                                {stageIcon(st.state)}
                              </div>
                              <div className="text-center">
                                <div className="text-[12px] font-medium text-slate-800">{st.label}</div>
                                <div className="mt-0.5 flex items-center justify-center gap-1 text-[9px] text-slate-400">
                                  <span className={`h-1.5 w-1.5 rounded-full ${PILLAR_DOT[st.pillar]}`} />
                                  {st.pillar}
                                </div>
                                <div className={`mt-0.5 text-[9px] font-medium ${st.state === "fail" ? "text-red-500" : st.state === "flag" ? "text-amber-500" : st.state === "ok" ? "text-emerald-500" : "text-slate-300"}`}>
                                  {STATE_LABEL[st.state]}
                                </div>
                              </div>
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Selected stage detail */}
                  {active && (
                    <div className={`rounded-lg border p-4 ${active.state === "fail" ? "border-red-200 bg-red-50/40" : active.state === "flag" ? "border-amber-200 bg-amber-50/40" : "border-slate-200 bg-white"}`}>
                      <div className="flex items-center gap-2">
                        <span className={`flex h-6 w-6 items-center justify-center rounded-full border-2 ${STATE_RING[active.state]}`}>{stageIcon(active.state)}</span>
                        <span className="font-display text-[14px] font-semibold text-slate-900">{active.label}</span>
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium capitalize text-slate-500">{active.pillar}</span>
                        {pipeline.failIndex === activeStage && (
                          <span className="rounded bg-red-100 px-2 py-0.5 text-[10px] font-semibold text-red-600">where it stopped</span>
                        )}
                      </div>
                      <p className="mt-2 text-[13px] text-slate-700">{active.hint}</p>
                    </div>
                  )}

                  {/* Raw evidence */}
                  <div className="rounded-lg border border-slate-200 bg-white p-4">
                    <div className="mb-2 text-[10px] font-semibold uppercase tracking-[0.5px] text-slate-400">Audit evidence ({detailRows.length} row{detailRows.length === 1 ? "" : "s"})</div>
                    <div className="flex flex-col divide-y divide-slate-100">
                      {detailRows.map((r, i) => (
                        <div key={`${r.pillar}-${i}`} className="flex flex-wrap items-center gap-3 py-2 text-[11px]">
                          <span className="flex items-center gap-1.5">
                            <span className={`h-1.5 w-1.5 rounded-full ${PILLAR_DOT[r.pillar]}`} />
                            <span className="w-16 text-slate-500">{r.pillar}</span>
                          </span>
                          <span className={`rounded px-2 py-0.5 font-medium capitalize ${DECISION_BADGE[r.policy_decision] ?? "bg-slate-100 text-slate-500"}`}>{r.policy_decision}</span>
                          <span className="font-mono text-[10px] text-slate-400">{r.model_id ?? "-"}</span>
                          {r.pii_redacted_count > 0 && <span className="text-slate-500">{r.pii_redacted_count} PII</span>}
                          <span className="min-w-0 flex-1 truncate text-slate-500">{r.detail}</span>
                          <span className="text-slate-400">{relTime(r.created_at)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
