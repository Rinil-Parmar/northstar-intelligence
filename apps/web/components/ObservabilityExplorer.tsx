"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Pager } from "@/components/Pager";
import { SkeletonLines } from "@/components/Skeleton";
import { queries } from "@/lib/queries";
import type { TraceStepRow, TraceSummary } from "@/lib/types";

type StageState = "ok" | "fail" | "flag" | "skipped" | "idle";

interface Stage {
  key: string;
  label: string;
  pillar: "harbour" | "lighthouse";
  state: StageState;
  hint: string;
}

interface Pipeline {
  kind: TraceSummary["kind"];
  stages: Stage[];
  failIndex: number; // -1 if none
}

interface Toast {
  kind: "info" | "error";
  msg: string;
}

const PILLAR_DOT: Record<string, string> = {
  harbour: "bg-teal-500",
  lighthouse: "bg-amber-500",
};

const STATE_RING: Record<StageState, string> = {
  ok: "border-emerald-500 bg-emerald-50 text-emerald-700",
  fail: "border-red-500 bg-red-50 text-red-600",
  flag: "border-amber-500 bg-amber-50 text-amber-700",
  skipped: "border-slate-200 bg-slate-50 text-slate-300",
  idle: "border-slate-200 bg-white text-slate-300",
};

const STATE_BADGE: Record<StageState, string> = {
  ok: "bg-emerald-50 text-emerald-700",
  fail: "bg-red-50 text-red-600",
  flag: "bg-amber-50 text-amber-700",
  skipped: "bg-slate-100 text-slate-600",
  idle: "bg-slate-100 text-slate-600",
};

const STATE_LABEL: Record<StageState, string> = {
  ok: "passed",
  fail: "stopped here",
  flag: "flagged",
  skipped: "not reached",
  idle: "",
};

const SPINE_FILL: Record<StageState, string> = {
  ok: "bg-emerald-400",
  fail: "bg-red-400",
  flag: "bg-amber-400",
  skipped: "bg-slate-200",
  idle: "bg-slate-200",
};

const DECISION_BADGE: Record<string, string> = {
  allow: "bg-emerald-50 text-emerald-700",
  retrieve: "bg-teal-50 text-teal-700",
  block: "bg-red-50 text-red-600",
  halt: "bg-red-50 text-red-600",
  reject: "bg-red-50 text-red-600",
  quarantine: "bg-amber-50 text-amber-700",
  reveal: "bg-amber-50 text-amber-700",
  denied: "bg-red-50 text-red-600",
};

const SHOW: { value: string; label: string }[] = [
  { value: "all", label: "Everything" },
  { value: "stopped", label: "Stopped or refused" },
  { value: "ask", label: "Questions" },
  { value: "retrieve", label: "Searches" },
  { value: "ingest", label: "Documents added" },
  { value: "access", label: "Private data access" },
  { value: "control", label: "Control changes" },
];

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

function stageIcon(state: StageState, shown: boolean) {
  if (!shown) return <Dot />;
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

  if (lhRow?.policy_decision === "policy-change") {
    const stages: Stage[] = lh.map((r, i) => ({
      key: `change-${i}`,
      label: "Control change",
      pillar: "lighthouse",
      state: "ok",
      hint: r.detail ?? "a control was changed",
    }));
    return { kind: "control", stages, failIndex: -1 };
  }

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
    } else if (d === "budget") {
      input = modelS = output = "skipped"; // refused for its cost, before anything ran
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
        label: "Retrieve context",
        pillar: "harbour",
        state: retrieveRow ? "ok" : "skipped",
        hint: retrieveRow ? retrieveRow.detail ?? "context fetched from the catalog" : "no retrieve recorded in this trace",
      },
      { key: "killswitch", label: "Kill switch", pillar: "lighthouse", state: ks, hint: ks === "fail" ? lhRow.detail ?? "agent halted by the kill switch" : "no halt in effect" },
      { key: "input", label: "Input guardrail", pillar: "lighthouse", state: input, hint: input === "fail" ? lhRow.detail ?? "blocked before the model" : input === "flag" ? lhRow.detail ?? "flagged for quarantine" : input === "skipped" ? "not reached" : "prompt scanned, clean" },
      { key: "model", label: "Model inference", pillar: "lighthouse", state: modelS, hint: modelS === "skipped" ? "not reached" : `routed to ${model}` },
      { key: "output", label: "Output guardrail", pillar: "lighthouse", state: output, hint: output === "fail" ? lhRow.detail ?? "raw PII in the output, blocked" : output === "skipped" ? "not reached" : "output scanned, clean" },
      { key: "decision", label: "Policy decision", pillar: "lighthouse", state: d === "allow" ? "ok" : d === "quarantine" ? "flag" : "fail", hint: `recorded decision: ${d}` },
    ];
    return { kind: "ask", stages, failIndex: firstFail(stages) };
  }

  if (retrieveRow) {
    const stages: Stage[] = [
      { key: "retrieve", label: "Retrieve context", pillar: "harbour", state: "ok", hint: retrieveRow.detail ?? "context fetched" },
      { key: "killswitch", label: "Kill switch", pillar: "lighthouse", state: "skipped", hint: "no inference in this trace" },
      { key: "input", label: "Input guardrail", pillar: "lighthouse", state: "skipped", hint: "no inference in this trace" },
      { key: "model", label: "Model inference", pillar: "lighthouse", state: "skipped", hint: "no inference in this trace" },
      { key: "decision", label: "Policy decision", pillar: "lighthouse", state: "skipped", hint: "retrieve only" },
    ];
    return { kind: "retrieve", stages, failIndex: -1 };
  }

  const accessRow = hb.find((r) => r.policy_decision === "reveal" || r.policy_decision === "denied");
  if (accessRow) {
    const denied = accessRow.policy_decision === "denied";
    const detail = accessRow.detail ?? "";
    const stages: Stage[] = [
      { key: "roles", label: "Access check", pillar: "harbour", state: denied ? "fail" : "ok", hint: denied ? detail : "the user's roles cover this document" },
      { key: "result", label: denied ? "Refused" : "Value unmasked", pillar: "harbour", state: denied ? "skipped" : "ok", hint: denied ? "nothing was shown or changed" : detail },
    ];
    return { kind: "access", stages, failIndex: firstFail(stages) };
  }

  const rejected = ingestRow?.policy_decision === "reject";
  const pii = ingestRow?.pii_redacted_count ?? 0;
  const stages: Stage[] = [
    { key: "quality", label: "Quality gate", pillar: "harbour", state: rejected ? "fail" : "ok", hint: rejected ? ingestRow?.detail ?? "rejected at the quality gate" : "schema, freshness and duplicate checks passed" },
    { key: "pii", label: "PII vault", pillar: "harbour", state: rejected ? "skipped" : "ok", hint: rejected ? "not reached" : `${pii} PII value${pii === 1 ? "" : "s"} vaulted` },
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
        <div key={it.label} className="flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5" title={it.on ? "Active" : "Available, not configured in this environment"}>
          <span className={`h-1.5 w-1.5 rounded-full ${it.on ? "bg-emerald-500" : "bg-slate-300"}`} />
          <span className="text-[11px] text-slate-500">{it.label}:</span>
          <span className="text-[11px] font-medium text-slate-700">{it.value}</span>
        </div>
      ))}
    </div>
  );
}

function Legend() {
  const items: { s: StageState; label: string }[] = [
    { s: "ok", label: "passed" },
    { s: "fail", label: "stopped here" },
    { s: "flag", label: "flagged" },
    { s: "skipped", label: "not reached" },
  ];
  return (
    <div className="flex flex-wrap items-center gap-3">
      {items.map((it) => (
        <span key={it.s} className="flex items-center gap-1.5 text-[11px] text-slate-500">
          <span className={`h-2.5 w-2.5 rounded-full border-2 ${STATE_RING[it.s]}`} />
          {it.label}
        </span>
      ))}
    </div>
  );
}

export function ObservabilityExplorer() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [replay, setReplay] = useState(0);
  const [revealed, setRevealed] = useState(0);
  const [activeStage, setActiveStage] = useState<number | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);

  const [page, setPage] = useState(1);
  const [show, setShow] = useState("all");
  const tracesQ = useQuery(queries.traces(page, show));
  const traces = tracesQ.data?.traces;
  const traceQ = useQuery({ ...queries.trace(selectedId ?? ""), enabled: selectedId !== null });
  const rows = selectedId ? traceQ.data?.rows : undefined;

  async function refresh() {
    const { data, isError } = await tracesQ.refetch();
    if (isError || !data) setToast({ kind: "error", msg: "Could not reach the services." });
    else setToast({ kind: "info", msg: data.total ? `Up to date. ${data.total} to look through.` : "Nothing to show yet." });
  }

  const loadTrace = useCallback((id: string) => {
    setSelectedId(id);
    setActiveStage(null);
    setReplay((n) => n + 1);
  }, []);

  // Deep link: /observability?trace=<id> (e.g. a row clicked in the Lighthouse activity log) opens
  // that trace straight away. Read from the URL on the client so no Suspense boundary is needed.
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("trace");
    if (id) {
      setQuery(id);
      loadTrace(id);
    }
  }, [loadTrace]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const pipeline = useMemo(() => (rows && rows.length > 0 ? derivePipeline(rows) : null), [rows]);

  // Reveal stages one by one so the trace visibly flows down the pipeline. This runs even under
  // reduced-motion (the sequence carries meaning); only the tweens and the pulse are toned down there.
  useEffect(() => {
    if (!pipeline) return;
    const n = pipeline.stages.length;
    setRevealed(0);
    setActiveStage(null);
    let i = 0;
    const timer = setInterval(() => {
      i += 1;
      setRevealed(i);
      if (i >= n) {
        clearInterval(timer);
        setActiveStage(pipeline.failIndex >= 0 ? pipeline.failIndex : n - 1);
      }
    }, 620);
    return () => clearInterval(timer);
  }, [pipeline, replay]);

  const detailRows = rows ?? [];
  const stages = pipeline?.stages ?? [];
  const active = activeStage != null ? stages[activeStage] : undefined;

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
            <label htmlFor="trace-search" className="mb-1 block text-[11px] font-medium text-slate-500">
              Find a trace by id
            </label>
            <div className="flex gap-2">
              <input
                id="trace-search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && query.trim() && loadTrace(query.trim())}
                placeholder="Paste a trace_id"
                className="min-w-0 flex-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-2 font-mono text-[11px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              />
              <button
                onClick={() => query.trim() && loadTrace(query.trim())}
                disabled={!query.trim()}
                title="Open this trace_id"
                className="rounded-md bg-slate-900 px-3 py-2 text-[11px] font-medium text-white hover:bg-slate-700 disabled:opacity-40"
              >
                Open
              </button>
            </div>
          </div>
          <div className="flex items-center justify-between px-4 py-2.5">
            <span className="text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-500">Recent traces</span>
            <button
              onClick={refresh}
              disabled={tracesQ.isFetching}
              title="Reload the recent traces from both pillars"
              className="flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:text-blue-800 disabled:opacity-50"
            >
              <svg width="12" height="12" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={tracesQ.isFetching ? "animate-spin motion-reduce:animate-none" : ""}>
                <path d="M12 7a5 5 0 11-1.5-3.5M12 1v3h-3" />
              </svg>
              {tracesQ.isFetching ? "Refreshing" : "Refresh"}
            </button>
          </div>
          <div className="px-4 pb-3">
            <label htmlFor="trace-show" className="sr-only">Which traces to show</label>
            <select
              id="trace-show"
              value={show}
              onChange={(e) => {
                setShow(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-2 text-[12px] text-slate-700 focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              {SHOW.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
            {(tracesQ.data?.missing.length ?? 0) > 0 && (
              <p role="alert" className="mt-2 text-[12px] text-amber-800">{tracesQ.data?.missing.join(" and ")} did not answer, so part of the list is missing.</p>
            )}
          </div>
          <div className="flex-1 overflow-y-auto border-t border-slate-100 max-lg:max-h-72">
            {tracesQ.isPending && (
              <div className="p-4">
                <SkeletonLines rows={6} className="h-12" label="Loading recent traces" />
              </div>
            )}
            {tracesQ.isError && !traces && (
              <div role="alert" className="px-4 py-6 text-[12px] text-red-600">Could not load the traces. Are the services running?</div>
            )}
            {traces && traces.length === 0 && (
              <div className="px-4 py-6 text-[12px] text-slate-500">{show === "all" ? "No traces yet. Run an ask or ingest a document, then Refresh." : "No recent trace matches this filter."}</div>
            )}
            {traces?.map((t) => {
              const sel = t.trace_id === selectedId;
              return (
                <button
                  key={t.trace_id}
                  onClick={() => loadTrace(t.trace_id)}
                  className={`flex w-full flex-col gap-1 border-b border-slate-100 px-4 py-3 text-left transition-colors ${sel ? "bg-blue-50" : "hover:bg-slate-50"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-[11px] text-slate-600">{t.trace_id}</span>
                    <span className={`flex-shrink-0 rounded px-1.5 py-0.5 text-[11px] font-semibold uppercase ${DECISION_BADGE[t.final_decision] ?? "bg-slate-100 text-slate-600"}`}>
                      {t.final_decision}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 text-[11px] text-slate-500">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium capitalize text-slate-600">{t.kind}</span>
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
          {tracesQ.data && (
            <div className="border-t border-slate-100 px-4 pb-4 pt-1">
              <Pager label="Traces" page={page} total={tracesQ.data.total} onPage={setPage} />
              {tracesQ.data.more && <p className="mt-2 text-[11px] text-slate-500">Older traces are not listed. Open one by its id.</p>}
            </div>
          )}
        </aside>

        {/* Right: the pipeline */}
        <main className="flex flex-col gap-5 p-6">
          {!selectedId && (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 text-center text-slate-500">
              <div className="font-display text-[15px] font-medium text-slate-500">Pick a trace to replay its journey</div>
              <p className="max-w-sm text-[13px]">
                Every request carries one trace_id across Harbour and Lighthouse. Select a trace to watch it flow through the
                governed pipeline and see exactly where it stopped.
              </p>
            </div>
          )}

          {selectedId && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-display text-[15px] font-semibold text-slate-900">
                    {pipeline?.kind === "ingest" ? "Ingestion trace" : pipeline?.kind === "retrieve" ? "Retrieve trace" : pipeline?.kind === "access" ? "Access trace" : pipeline?.kind === "control" ? "Control change" : "Ask trace"}
                  </div>
                  <div className="mt-0.5 break-all font-mono text-[11px] text-slate-500">{selectedId}</div>
                </div>
                <button
                  onClick={() => setReplay((n) => n + 1)}
                  disabled={!pipeline}
                  title="Replay the flow animation"
                  className="flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-2 text-[12px] font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-40"
                >
                  <svg width="13" height="13" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M12 7a5 5 0 11-1.5-3.5M12 1v3h-3" />
                  </svg>
                  Replay
                </button>
              </div>

              {traceQ.isPending && <SkeletonLines rows={4} className="h-16" label="Loading the trace" />}
              {traceQ.isError && !rows && (
                <div role="alert" className="text-[13px] text-red-600">Could not load this trace.</div>
              )}
              {rows && rows.length === 0 && <div className="text-[13px] text-slate-500">No audit rows for this trace.</div>}

              {pipeline && (
                <>
                  <div className="rounded-lg border border-slate-200 bg-white p-5">
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-500">Governed pipeline</span>
                      <Legend />
                    </div>
                    <ol className="relative">
                      {stages.map((st, i) => {
                        const nodeShown = i < revealed;
                        const segFilled = revealed > i + 1;
                        const isFail = i === pipeline.failIndex;
                        const isActive = activeStage === i;
                        const last = i === stages.length - 1;
                        return (
                          <li key={st.key} className="flex gap-4">
                            <div className="flex flex-col items-center">
                              <div
                                className={`${nodeShown ? (isFail ? "ns-node-fail" : "ns-node") : ""} flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-full border-2 transition-all ${STATE_RING[nodeShown ? st.state : "idle"]} ${isActive ? "ring-2 ring-slate-900/10 ring-offset-2" : ""}`}
                                style={{ opacity: nodeShown ? 1 : 0.4 }}
                              >
                                {stageIcon(st.state, nodeShown)}
                              </div>
                              {!last && (
                                <div className="relative my-1 min-h-[30px] w-0.5 flex-1 overflow-hidden rounded bg-slate-200">
                                  <div data-filled={segFilled} className={`ns-spine-fill absolute inset-0 ${SPINE_FILL[st.state]}`} />
                                </div>
                              )}
                            </div>
                            <button
                              onClick={() => nodeShown && setActiveStage(i)}
                              disabled={!nodeShown}
                              className={`mb-3 flex-1 rounded-lg border px-4 py-3 text-left transition-all ${isActive ? "border-slate-300 bg-slate-50" : "border-transparent hover:border-slate-200"}`}
                              style={{ opacity: nodeShown ? 1 : 0.4 }}
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-display text-[14px] font-semibold text-slate-900">{st.label}</span>
                                <span className="flex items-center gap-1 text-[11px] text-slate-500">
                                  <span className={`h-1.5 w-1.5 rounded-full ${PILLAR_DOT[st.pillar]}`} />
                                  {st.pillar}
                                </span>
                                {nodeShown && (
                                  <span className={`rounded px-2 py-0.5 text-[11px] font-semibold ${STATE_BADGE[st.state]}`}>
                                    {STATE_LABEL[st.state]}
                                  </span>
                                )}
                              </div>
                              <div className="mt-1 text-[12px] text-slate-500">{nodeShown ? st.hint : "waiting..."}</div>
                            </button>
                          </li>
                        );
                      })}
                    </ol>
                  </div>

                  {active && (
                    <div className={`rounded-lg border p-4 ${active.state === "fail" ? "border-red-200 bg-red-50/40" : active.state === "flag" ? "border-amber-200 bg-amber-50/40" : "border-slate-200 bg-white"}`}>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`flex h-6 w-6 items-center justify-center rounded-full border-2 ${STATE_RING[active.state]}`}>{stageIcon(active.state, true)}</span>
                        <span className="font-display text-[14px] font-semibold text-slate-900">{active.label}</span>
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium capitalize text-slate-600">{active.pillar}</span>
                        {pipeline.failIndex === activeStage && (
                          <span className="rounded bg-red-100 px-2 py-0.5 text-[11px] font-semibold text-red-600">this is where it stopped</span>
                        )}
                      </div>
                      <p className="mt-2 text-[13px] text-slate-700">{active.hint}</p>
                    </div>
                  )}

                  <div className="rounded-lg border border-slate-200 bg-white p-4">
                    <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-500">
                      Audit evidence ({detailRows.length} row{detailRows.length === 1 ? "" : "s"})
                    </div>
                    <div className="flex flex-col divide-y divide-slate-100">
                      {detailRows.map((r, i) => (
                        <div key={`${r.pillar}-${i}`} className="flex flex-wrap items-center gap-3 py-2 text-[11px]">
                          <span className="flex items-center gap-1.5">
                            <span className={`h-1.5 w-1.5 rounded-full ${PILLAR_DOT[r.pillar]}`} />
                            <span className="w-16 text-slate-500">{r.pillar}</span>
                          </span>
                          <span className={`rounded px-2 py-0.5 font-medium capitalize ${DECISION_BADGE[r.policy_decision] ?? "bg-slate-100 text-slate-600"}`}>{r.policy_decision}</span>
                          <span className="font-mono text-[11px] text-slate-500">{r.model_id ?? "-"}</span>
                          {r.pii_redacted_count > 0 && <span className="text-slate-500">{r.pii_redacted_count} PII</span>}
                          <span className="min-w-0 flex-1 truncate text-slate-500">{r.detail}</span>
                          <span className="text-slate-500">{relTime(r.created_at)}</span>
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

      {toast && (
        <div
          role="status"
          className={`ns-toast fixed bottom-6 right-6 z-50 max-w-sm rounded-md border px-4 py-2.5 text-[13px] shadow-lg ${toast.kind === "error" ? "border-red-200 bg-red-50 text-red-700" : "border-slate-200 bg-white text-slate-700"}`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  );
}
