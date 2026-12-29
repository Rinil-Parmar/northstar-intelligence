"use client";

import { useEffect, useState } from "react";

import { PAGE_SIZE, Pager } from "@/components/Pager";
import { useToast } from "@/components/Toast";
import type { AgentInfo, AgentRunHistory, AgentRunResponse, StoredRun } from "@/lib/types";

type Field = {
  label: string;
  name: string;
  type: "text" | "number" | "select";
  options?: string[];
  placeholder?: string;
};

// Per-agent input forms. Unknown agents fall back to a single question field.
const FORMS: Record<string, Field[]> = {
  "policy-expense": [
    { label: "Question", name: "question", type: "text", placeholder: "Can I expense a client dinner for 4 people?" },
    { label: "Amount (CAD)", name: "amount", type: "number", placeholder: "1500" },
  ],
  "credit-risk": [
    { label: "Question", name: "question", type: "text", placeholder: "Approve this commercial facility?" },
    { label: "Risk tier", name: "risk_tier", type: "select", options: ["standard", "elevated", "high"] },
  ],
};
const FALLBACK: Field[] = [{ label: "Question", name: "question", type: "text", placeholder: "Ask the agent..." }];

function fieldsFor(key: string): Field[] {
  return FORMS[key] ?? FALLBACK;
}

function initInputs(key: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of fieldsFor(key)) out[f.name] = f.type === "select" ? (f.options?.[0] ?? "") : "";
  return out;
}

type RunError = { reasons?: string[]; trace_id?: string };

function TraceChip({ traceId }: { traceId: string }) {
  if (!traceId) return null;
  return (
    <div className="flex items-center gap-2 rounded-md bg-slate-100 px-3 py-2">
      <span className="text-[10px] font-medium uppercase tracking-[0.5px] text-slate-500">trace</span>
      <span className="break-all font-mono text-[11px] text-slate-600">{traceId}</span>
    </div>
  );
}

function relTime(iso: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const secs = Math.max(0, Math.round((Date.now() - then) / 1000));
  if (secs < 60) return "just now";
  const mins = Math.round(secs / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.round(hrs / 24)}d ago`;
}

function StatusDot({ status }: { status: string }) {
  const color =
    status === "completed"
      ? "bg-emerald-500"
      : status === "awaiting_human"
        ? "bg-amber-500"
        : status === "refused"
          ? "bg-red-500"
          : "bg-slate-400";
  return <span className={`h-2 w-2 flex-shrink-0 rounded-full ${color}`} aria-hidden="true" />;
}

function Citations({ result }: { result: AgentRunResponse }) {
  if (result.citations.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {result.citations.map((c, j) => (
        <span
          key={`${c.doc_id}-${c.chunk_index}`}
          className="flex items-center gap-1 rounded bg-slate-100 px-2.5 py-1 font-mono text-[11px] text-slate-600"
        >
          [{j + 1}] {c.doc_id} #chunk{c.chunk_index}
        </span>
      ))}
    </div>
  );
}

export function KnowledgeAgents() {
  const { toast } = useToast();
  const [agents, setAgents] = useState<AgentInfo[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selected, setSelected] = useState("");
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [result, setResult] = useState<AgentRunResponse | null>(null);
  const [runError, setRunError] = useState<RunError | null>(null);
  const [running, setRunning] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [runs, setRuns] = useState<StoredRun[]>([]);
  const [runsTotal, setRunsTotal] = useState(0);
  const [runsPage, setRunsPage] = useState(1);
  const [runsRefresh, setRunsRefresh] = useState(0);
  const [reviews, setReviews] = useState<StoredRun[]>([]);

  // Other people's runs this user can sign off.
  useEffect(() => {
    let alive = true;
    fetch("/api/agents/reviews", { cache: "no-store" })
      .then((r) => (r.ok ? (r.json() as Promise<AgentRunHistory>) : null))
      .then((data) => {
        if (alive) setReviews(data?.runs ?? []);
      })
      .catch(() => {
        /* best-effort, like the history below */
      });
    return () => {
      alive = false;
    };
  }, [runsRefresh]);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const offset = (runsPage - 1) * PAGE_SIZE;
        const r = await fetch(`/api/agents/runs?limit=${PAGE_SIZE}&offset=${offset}`, { cache: "no-store" });
        if (!r.ok) return;
        const data = (await r.json()) as AgentRunHistory;
        if (!alive) return;
        setRuns(data.runs ?? []);
        setRunsTotal(data.total ?? 0);
      } catch {
        /* history is best-effort; a live run still works without it */
      }
    })();
    return () => {
      alive = false;
    };
  }, [runsPage, runsRefresh]);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const r = await fetch("/api/agents", { cache: "no-store" });
        const data = await r.json();
        if (!alive) return;
        if (!r.ok || !Array.isArray(data)) {
          setLoadError("Could not load agents. Is the Navigator service running?");
          setAgents([]);
          return;
        }
        setAgents(data as AgentInfo[]);
        if (data.length > 0) {
          setSelected(data[0].key);
          setInputs(initInputs(data[0].key));
        }
      } catch {
        if (alive) {
          setLoadError("Could not reach the Navigator service. Is the local stack running?");
          setAgents([]);
        }
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  function pick(key: string) {
    setSelected(key);
    setInputs(initInputs(key));
    setResult(null);
    setRunError(null);
    setNote("");
  }

  // Reopen a persisted run in the result pane. A StoredRun is an AgentRunResponse plus audit fields,
  // so a still-pending run can be resumed straight from history.
  function openRun(rn: StoredRun) {
    setResult(rn);
    setRunError(null);
    setRunning(false);
    setNote("");
  }

  // Open a specific run named in ?run= (from the dashboard's "approvals waiting"), so a reviewer lands
  // straight on the run to decide. Navigator returns only runs this user started or may sign off.
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("run");
    if (!id) return;
    (async () => {
      try {
        const r = await fetch(`/api/agents/runs/${id}`, { cache: "no-store" });
        if (r.ok) openRun((await r.json()) as StoredRun);
      } catch {
        /* a missing run just leaves the picker as-is */
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run() {
    if (!selected || busy) return;
    setBusy(true);
    setRunning(true);
    setResult(null);
    setRunError(null);
    setNote("");
    try {
      const r = await fetch(`/api/agents/${selected}/run`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ inputs }),
      });
      const data = await r.json();
      if (!r.ok) {
        const err = (data?.detail as RunError) ?? { reasons: [`Request failed (${r.status})`] };
        setRunError(err);
        toast("error", err.reasons?.[0] ?? "Agent run failed.");
      } else {
        const res = data as AgentRunResponse;
        setResult(res);
        setRunsPage(1); // the new run sorts first
        setRunsRefresh((n) => n + 1);
        if (res.status === "awaiting_human") toast("info", "Paused. Someone else has to sign this off.");
        else toast("success", "Agent run complete.");
      }
    } catch {
      setRunError({ reasons: ["Could not reach the Navigator service. Is the local stack running?"] });
      toast("error", "Could not reach the Navigator service.");
    } finally {
      setBusy(false);
      setRunning(false);
    }
  }

  async function decide(action: "approve" | "reject" | "override") {
    if (!result || busy) return;
    setBusy(true);
    try {
      const r = await fetch(`/api/agents/${result.agent_key}/resume`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ thread_id: result.thread_id, decision: { action, note } }),
      });
      const data = await r.json();
      if (!r.ok) {
        const err = (data?.detail as RunError) ?? { reasons: [`Request failed (${r.status})`] };
        setRunError(err);
        toast("error", err.reasons?.[0] ?? "Could not submit the decision.");
      } else {
        setResult(data as AgentRunResponse);
        setRunsRefresh((n) => n + 1);
        toast("success", `Decision submitted: ${action}.`);
      }
    } catch {
      setRunError({ reasons: ["Could not reach the Navigator service."] });
      toast("error", "Could not reach the Navigator service.");
    } finally {
      setBusy(false);
    }
  }

  // A run just started here is this user's own, so only a stored run can be theirs to decide.
  const canDecide = Boolean(result && "can_decide" in result && (result as StoredRun).can_decide);
  const selectedAgent = agents?.find((a) => a.key === selected) ?? null;

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      {/* Agent picker + run form */}
      <aside className="flex w-full flex-shrink-0 flex-col gap-4 border-b border-slate-200 bg-[#FAFBFC] p-5 lg:w-80 lg:border-b-0 lg:border-r lg:overflow-y-auto">
        <div>
          <h2 className="text-[13px] font-semibold text-slate-900">Knowledge Agents</h2>
          <p className="mt-1 text-[11px] text-slate-500">
            Grounded in Harbour, routed through Lighthouse, with a human sign-off on anything consequential.
          </p>
        </div>

        {agents === null && <div className="h-20 animate-pulse rounded-md bg-slate-100" />}

        {agents && agents.length > 0 && (
          <div className="flex flex-col gap-2">
            {agents.map((a) => {
              const active = a.key === selected;
              return (
                <button
                  key={a.key}
                  onClick={() => pick(a.key)}
                  aria-pressed={active}
                  className={`rounded-md border px-3 py-2.5 text-left transition-colors focus-visible:ring-2 focus-visible:ring-blue-500 ${
                    active ? "border-indigo-600 bg-indigo-50" : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="text-[13px] font-semibold text-slate-900">{a.name}</div>
                  <div className="mt-0.5 text-[11px] leading-relaxed text-slate-500">{a.description}</div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {a.roles.map((rl) => (
                      <span key={rl} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                        {rl}
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {agents && agents.length === 0 && (
          <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2.5 text-[11px] text-amber-800">
            {loadError ?? "No agents available."}
          </p>
        )}

        {selectedAgent && (
          <form
            className="flex flex-col gap-3 border-t border-slate-200 pt-4"
            onSubmit={(e) => {
              e.preventDefault();
              run();
            }}
          >
            {fieldsFor(selected).map((f) => (
              <div key={f.name} className="flex flex-col gap-1">
                <label htmlFor={`f-${f.name}`} className="text-[11px] font-medium text-slate-600">
                  {f.label}
                </label>
                {f.type === "select" ? (
                  <select
                    id={`f-${f.name}`}
                    value={inputs[f.name] ?? ""}
                    onChange={(e) => setInputs((v) => ({ ...v, [f.name]: e.target.value }))}
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                  >
                    {f.options?.map((o) => (
                      <option key={o} value={o}>
                        {o}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    id={`f-${f.name}`}
                    type={f.type}
                    inputMode={f.type === "number" ? "decimal" : undefined}
                    value={inputs[f.name] ?? ""}
                    placeholder={f.placeholder}
                    onChange={(e) => setInputs((v) => ({ ...v, [f.name]: e.target.value }))}
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                  />
                )}
              </div>
            ))}
            <button
              type="submit"
              disabled={busy}
              className="mt-1 rounded-md bg-blue-600 px-3.5 py-2.5 text-[13px] font-medium text-white hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40"
            >
              {running ? "Running..." : "Run agent"}
            </button>
            <p className="text-[11px] text-slate-400">Runs with your signed-in entitlements, enforced on the server, which set what Harbour will return.</p>
          </form>
        )}

        {reviews.length > 0 && (
          <div className="flex flex-col gap-2 border-t border-slate-200 pt-4">
            <h3 className="text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-500">Waiting for your review</h3>
            <ul className="flex flex-col gap-1.5">
              {reviews.map((rn) => (
                <li key={rn.id}>
                  <button
                    onClick={() => openRun(rn)}
                    className="w-full rounded-md border border-amber-200 bg-amber-50 px-2.5 py-2 text-left hover:bg-amber-100 focus-visible:ring-2 focus-visible:ring-blue-500"
                  >
                    <span className="block truncate text-[12px] font-medium text-slate-800">{rn.question || "(no question)"}</span>
                    <span className="mt-0.5 block truncate text-[11px] text-slate-600">
                      {rn.owner}, {relTime(rn.created_at)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {runs.length > 0 && (
          <div className="flex flex-col gap-2 border-t border-slate-200 pt-4">
            <div className="flex items-center justify-between">
              <h3 className="text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-500">Recent runs</h3>
              <span className="text-[10px] text-slate-400">{runsTotal}</span>
            </div>
            <ul className="flex flex-col gap-1.5">
              {runs.map((rn) => {
                const active = result && "id" in result && (result as StoredRun).id === rn.id;
                const agentName = agents?.find((a) => a.key === rn.agent_key)?.name ?? rn.agent_key;
                return (
                  <li key={rn.id}>
                    <button
                      onClick={() => openRun(rn)}
                      aria-pressed={!!active}
                      className={`w-full rounded-md border px-2.5 py-2 text-left transition-colors focus-visible:ring-2 focus-visible:ring-blue-500 ${
                        active ? "border-indigo-600 bg-indigo-50" : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center gap-1.5">
                        <StatusDot status={rn.status} />
                        <span className="truncate text-[12px] font-medium text-slate-800">
                          {rn.question || "(no question)"}
                        </span>
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400">
                        <span>{agentName}</span>
                        <span>·</span>
                        <span>{relTime(rn.created_at)}</span>
                        {rn.status === "awaiting_human" && <span className="text-amber-600">· awaiting review</span>}
                        {rn.decision && <span className="text-slate-500">· {rn.decision.action}</span>}
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
            <Pager label="Recent runs" page={runsPage} total={runsTotal} onPage={setRunsPage} />
          </div>
        )}
      </aside>

      {/* Run result */}
      <section className="flex min-w-0 flex-1 flex-col gap-5 p-6 lg:overflow-y-auto">
        {!result && !runError && !running && (
          <div className="m-auto max-w-sm text-center">
            <p className="text-sm text-slate-500">
              Pick an agent and run it. If a decision crosses policy, the run pauses until someone else with the right
              role signs it off.
            </p>
          </div>
        )}

        {running && (
          <div className="flex flex-col gap-3">
            <div className="h-5 w-40 animate-pulse rounded bg-slate-100" />
            <div className="h-24 animate-pulse rounded-lg bg-slate-100" />
          </div>
        )}

        {runError && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-5">
            <div className="flex items-center gap-2">
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#B91C1C" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
                <circle cx="8" cy="8" r="6.5" />
                <path d="M8 5v3.5M8 11h.01" />
              </svg>
              <span className="text-sm font-semibold text-red-700">This did not go through</span>
            </div>
            <ul className="mt-2 list-inside list-disc text-[13px] text-red-700">
              {(runError.reasons ?? ["Request failed."]).map((reason, i) => (
                <li key={i}>{reason}</li>
              ))}
            </ul>
            {runError.trace_id && (
              <div className="mt-3">
                <TraceChip traceId={runError.trace_id} />
              </div>
            )}
          </div>
        )}

        {result && result.status === "awaiting_human" && (
          <div className="flex flex-col gap-4">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-5">
              <div className="flex items-center gap-2">
                <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#B45309" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M9 2l6 2.5v4.5c0 3.87-2.63 6.56-6 7.88C5.63 15.56 3 12.87 3 9V4.5L9 2z" />
                </svg>
                <span className="text-sm font-semibold text-amber-800">Human review required</span>
              </div>
              {typeof result.review?.reason === "string" && (
                <p className="mt-2 text-[13px] text-amber-800">
                  <span className="font-semibold">Why it stopped:</span> {result.review.reason}
                </p>
              )}
              <p className="mt-2 text-[13px] text-amber-800">
                {canDecide
                  ? `${(result.review?.prompt as string) ?? "Do you accept this recommendation?"} Your decision applies to this request only and is saved with your name.`
                  : `Someone else in ${result.approver_role ?? "the reviewing team"} has to decide this. Whoever starts a run cannot sign it off. It is on their dashboard now.`}
              </p>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="mb-2 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">
                AI recommendation
              </div>
              <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-slate-800">{result.assessment}</p>
              <div className="mt-3">
                <Citations result={result} />
              </div>
            </div>

            {canDecide && (
              <div className="rounded-lg border border-slate-200 bg-white p-5">
                <label htmlFor="review-note" className="text-[11px] font-medium text-slate-600">
                  Reviewer note (optional)
                </label>
                <textarea
                  id="review-note"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  rows={2}
                  placeholder="Add context for the audit trail..."
                  className="mt-1 w-full rounded-md border border-slate-200 bg-white px-2.5 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                />
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    onClick={() => decide("approve")}
                    disabled={busy}
                    className="rounded-md bg-green-700 px-4 py-2 text-[13px] font-semibold text-white hover:bg-green-800 focus-visible:ring-2 focus-visible:ring-green-600 disabled:opacity-40"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => decide("reject")}
                    disabled={busy}
                    className="rounded-md bg-red-700 px-4 py-2 text-[13px] font-semibold text-white hover:bg-red-800 focus-visible:ring-2 focus-visible:ring-red-600 disabled:opacity-40"
                  >
                    Reject
                  </button>
                  <button
                    onClick={() => decide("override")}
                    disabled={busy}
                    className="rounded-md border border-slate-300 bg-white px-4 py-2 text-[13px] font-medium text-slate-700 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40"
                  >
                    Override
                  </button>
                </div>
                <ul className="mt-3 flex flex-col gap-0.5 text-[11px] text-slate-500">
                  <li>Approve: you agree with the AI, even when its answer is no.</li>
                  <li>Reject: you do not accept its answer.</li>
                  <li>Override: you allow the request on your own judgement, whatever the AI says.</li>
                </ul>
              </div>
            )}
            <TraceChip traceId={result.trace_id} />
          </div>
        )}

        {result && result.status !== "awaiting_human" && (
          <div className="flex flex-col gap-4">
            <div
              className={`rounded-lg border p-5 ${
                result.grounded ? "border-slate-200 bg-white" : "border-amber-200 bg-amber-50"
              }`}
            >
              <div className="mb-2 flex flex-wrap items-center gap-2">
                {result.grounded ? (
                  <span className="rounded bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-600">Grounded</span>
                ) : (
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-700">
                    No entitled sources
                  </span>
                )}
                {result.decision && (
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                      result.decision.action === "reject"
                        ? "bg-red-50 text-red-600"
                        : "bg-emerald-50 text-emerald-600"
                    }`}
                  >
                    {result.decision.action === "reject" ? "Rejected" : result.decision.action === "override" ? "Overridden" : "Approved"} by {"decided_by" in result && (result as StoredRun).decided_by ? (result as StoredRun).decided_by : "reviewer"}
                  </span>
                )}
                {result.model_id && (
                  <span className="font-mono text-[10px] text-slate-400">{result.model_id}</span>
                )}
              </div>
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer}</p>
              <div className="mt-3">
                <Citations result={result} />
              </div>
            </div>
            <TraceChip traceId={result.trace_id} />
          </div>
        )}
      </section>
    </div>
  );
}
