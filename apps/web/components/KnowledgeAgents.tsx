"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { create } from "zustand";

import { Pager } from "@/components/Pager";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { queries } from "@/lib/queries";
import type { AgentRunResponse, StoredRun } from "@/lib/types";
import { useLive } from "@/lib/use-live";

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

// Kept outside the screen, so a run carries on, and its result is still there, after a visit to another page.
interface Desk {
  selected: string;
  inputs: Record<string, string>;
  result: AgentRunResponse | null;
  runError: RunError | null;
  running: boolean;
}
const useDesk = create<Desk>(() => ({ selected: "", inputs: {}, result: null, runError: null, running: false }));
const setDesk = useDesk.setState;

function TraceChip({ traceId }: { traceId: string }) {
  if (!traceId) return null;
  return (
    <div className="flex items-center gap-2 rounded-md bg-slate-100 px-3 py-2">
      <span className="text-[11px] font-medium uppercase tracking-[0.5px] text-slate-500">trace</span>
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
          [{c.number ?? j + 1}] {c.doc_id} #chunk{c.chunk_index}
        </span>
      ))}
    </div>
  );
}

export function KnowledgeAgents() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const { selected, inputs, result: kept, runError, running } = useDesk();
  const [deciding, setDeciding] = useState(false);
  const busy = running || deciding;
  const [note, setNote] = useState("");
  const [runsPage, setRunsPage] = useState(1);
  const agentsQ = useQuery(queries.agents());
  const agents = agentsQ.data;
  const runsQ = useQuery(queries.agentRuns(runsPage));
  const runs = runsQ.data?.runs ?? [];
  const runsTotal = runsQ.data?.total ?? 0;
  const reviewsQ = useLive(queries.reviews());
  const reviews = reviewsQ.data?.runs ?? []; // other people's runs this user can sign off
  // Someone may have decided this user's run since it was opened, so prefer the copy in the history.
  const result = runs.find((r) => r.thread_id === kept?.thread_id) ?? kept;

  const refreshRuns = () =>
    Promise.all([["agent-runs"], ["approvals", "runs"]].map((queryKey) => qc.invalidateQueries({ queryKey })));

  useEffect(() => {
    if (agents?.length && !agents.some((a) => a.key === selected)) pick(agents[0].key);
  }, [agents, selected]);

  function pick(key: string) {
    setDesk({ selected: key, inputs: initInputs(key), runError: null, ...(running ? {} : { result: null }) });
    setNote("");
  }

  // Reopen a persisted run in the result pane. A StoredRun is an AgentRunResponse plus audit fields,
  // so a still-pending run can be resumed straight from history.
  function openRun(rn: StoredRun) {
    setDesk({ result: rn, runError: null });
    setNote("");
  }

  // A run opened from a list is not kept between visits: what it was waiting for may have been decided.
  // ?run= names one to open (from the dashboard's "approvals waiting"), so a reviewer lands straight on it.
  // Navigator returns only runs this user started or may sign off.
  useEffect(() => {
    const opened = useDesk.getState().result;
    if (opened && "id" in opened) setDesk({ result: null });
    const id = new URLSearchParams(window.location.search).get("run");
    if (!id) return;
    (async () => {
      try {
        const r = await fetch(`/api/agents/runs/${encodeURIComponent(id)}`, { cache: "no-store" });
        if (r.ok) openRun((await r.json()) as StoredRun);
      } catch {
        /* a missing run just leaves the picker as-is */
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run() {
    if (!selected || busy) return;
    setDesk({ running: true, result: null, runError: null });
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
        setDesk({ runError: err });
        toast("error", err.reasons?.[0] ?? "Agent run failed.");
      } else {
        const res = data as AgentRunResponse;
        setDesk({ result: res });
        setRunsPage(1); // the new run sorts first
        void refreshRuns();
        if (res.status === "awaiting_human") toast("info", "Paused. Someone else has to sign this off.");
        else toast("success", "Agent run complete.");
      }
    } catch {
      setDesk({ runError: { reasons: ["Could not reach the Navigator service. Is the local stack running?"] } });
      toast("error", "Could not reach the Navigator service.");
    } finally {
      setDesk({ running: false });
    }
  }

  async function decide(action: "approve" | "reject" | "override") {
    if (!result || busy) return;
    setDeciding(true);
    try {
      const r = await fetch(`/api/agents/${result.agent_key}/resume`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ thread_id: result.thread_id, decision: { action, note } }),
      });
      const data = await r.json();
      if (!r.ok) {
        const err = (data?.detail as RunError) ?? { reasons: [`Request failed (${r.status})`] };
        setDesk({ runError: err });
        toast("error", err.reasons?.[0] ?? "Could not submit the decision.");
      } else {
        setDesk({ result: data as AgentRunResponse, runError: null });
        void refreshRuns();
        toast("success", `Decision submitted: ${action}.`);
      }
    } catch {
      setDesk({ runError: { reasons: ["Could not reach the Navigator service."] } });
      toast("error", "Could not reach the Navigator service.");
    } finally {
      setDeciding(false);
    }
  }

  const loadError = agentsQ.isError ? "Could not load agents. Is the Navigator service running?" : null;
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

        {agentsQ.isPending && <SkeletonLines rows={2} className="h-20" label="Loading the agents" />}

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
                      <span key={rl} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                        {rl}
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {!agentsQ.isPending && !agents?.length && (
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
                    onChange={(e) => setDesk({ inputs: { ...inputs, [f.name]: e.target.value } })}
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
                    onChange={(e) => setDesk({ inputs: { ...inputs, [f.name]: e.target.value } })}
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
            <p className="text-[11px] text-slate-500">Runs with your signed-in entitlements, enforced on the server, which set what Harbour will return.</p>
          </form>
        )}

        {reviewsQ.isError && (
          <p role="alert" className="border-t border-slate-200 pt-4 text-[11px] text-red-600">
            Could not check what is waiting for your review.
          </p>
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
              <span className="text-[11px] text-slate-500">{runsTotal}</span>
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
                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                        <span>{agentName}</span>
                        <span>·</span>
                        <span>{relTime(rn.created_at)}</span>
                        {rn.status === "awaiting_human" && <span className="text-amber-700">· awaiting review</span>}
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
            <p className="text-[13px] text-slate-500">
              Reading your documents and writing a recommendation. You can visit other pages while it works.
            </p>
            <SkeletonLines rows={2} className="h-24" label="The agent is working" />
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
              <div className="mb-2 text-[11px] font-medium uppercase tracking-[0.5px] text-slate-500">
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
                  <span className="rounded bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">Grounded</span>
                ) : (
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                    No entitled sources
                  </span>
                )}
                {result.decision && (
                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                      result.decision.action === "reject"
                        ? "bg-red-50 text-red-600"
                        : "bg-emerald-50 text-emerald-700"
                    }`}
                  >
                    {result.decision.action === "reject" ? "Rejected" : result.decision.action === "override" ? "Overridden" : "Approved"} by {"decided_by" in result && (result as StoredRun).decided_by ? (result as StoredRun).decided_by : "reviewer"}
                  </span>
                )}
                {result.model_id && (
                  <span className="font-mono text-[11px] text-slate-500">{result.model_id}</span>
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
