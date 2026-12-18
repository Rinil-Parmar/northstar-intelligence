"use client";

import { useState } from "react";

import { useRole } from "@/lib/store";
import type { AskResponse } from "@/lib/types";

const NOTEBOOKS = [
  { title: "Q4 Credit Risk Analysis", meta: "12 messages · 2h ago" },
  { title: "Market Volatility Assessment", meta: "8 messages · Yesterday" },
  { title: "OSFI E-23 Compliance Review", meta: "15 messages · 2 days ago" },
  { title: "Portfolio Stress Testing", meta: "6 messages · 3 days ago" },
  { title: "Mortgage Rate Forecasting", meta: "4 messages · 5 days ago" },
  { title: "AML Transaction Screening", meta: "9 messages · 1 week ago" },
];

type Turn = { question: string; answer: AskResponse | null; error: string | null };

function GuardrailDot({ tone }: { tone: "pass" | "pending" }) {
  return (
    <span className={`h-1.5 w-1.5 flex-shrink-0 rounded-full ${tone === "pass" ? "bg-emerald-600" : "bg-amber-600"}`} />
  );
}

export function NavigatorWorkspace() {
  const role = useRole((s) => s.role);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);

  const latest = turns.length > 0 ? turns[turns.length - 1] : null;
  const ctx = latest?.answer ?? null;

  async function send() {
    const question = input.trim();
    if (!question || loading) return;
    setInput("");
    setLoading(true);
    const idx = turns.length;
    setTurns((t) => [...t, { question, answer: null, error: null }]);
    try {
      const r = await fetch("/api/ask", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ question, roles: [role] }),
      });
      const data = await r.json();
      setTurns((t) => {
        const next = [...t];
        if (!r.ok) {
          const reasons = data?.detail?.reasons as string[] | undefined;
          next[idx] = { question, answer: null, error: reasons?.join("; ") || data?.detail?.reason || `Request failed (${r.status})` };
        } else {
          next[idx] = { question, answer: data as AskResponse, error: null };
        }
        return next;
      });
    } catch {
      setTurns((t) => {
        const next = [...t];
        next[idx] = { question, answer: null, error: "Could not reach the Navigator service. Is the local stack running?" };
        return next;
      });
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1">
      {/* Notebook list */}
      <aside className="flex w-70 flex-shrink-0 flex-col border-r border-slate-200 bg-[#FAFBFC]">
        <div className="border-b border-slate-200 p-4">
          <div className="relative">
            <label htmlFor="nb-search" className="sr-only">
              Search notebooks
            </label>
            <input
              id="nb-search"
              type="text"
              placeholder="Search notebooks..."
              className="w-full rounded-md border border-slate-200 bg-white py-2 pl-8 pr-3 text-xs text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            />
            <svg className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2" width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#94A3B8" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
              <circle cx="6" cy="6" r="4" />
              <path d="M9 9l3 3" />
            </svg>
          </div>
        </div>
        <div className="flex flex-1 flex-col overflow-y-auto">
          {NOTEBOOKS.map((n, i) => (
            <button
              key={n.title}
              className={`border-b border-slate-100 px-4 py-3.5 text-left ${
                i === 0 ? "border-l-2 border-l-blue-600 bg-blue-50" : "hover:bg-slate-50"
              }`}
            >
              <div className={`text-[13px] text-slate-900 ${i === 0 ? "font-semibold" : "font-medium"}`}>{n.title}</div>
              <div className="mt-0.5 text-[11px] text-slate-400">{n.meta}</div>
            </button>
          ))}
        </div>
      </aside>

      {/* Conversation */}
      <section className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-3 border-b border-slate-100 px-6 py-3.5">
          <div className="text-sm font-semibold text-slate-900">Q4 Credit Risk Analysis</div>
          <span className="rounded bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-700">Analysis</span>
          <div className="flex-1" />
          <div className="flex items-center gap-1.5 text-[11px] text-emerald-600">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
            HITL Active
          </div>
        </div>

        <div className="flex flex-1 flex-col gap-6 overflow-y-auto p-6">
          {turns.length === 0 && !loading && (
            <div className="m-auto max-w-sm text-center">
              <p className="text-sm text-slate-500">
                Ask Navigator to begin. Answers are grounded in the Harbour sources your role is entitled to, routed through Lighthouse, and returned with citations and a trace.
              </p>
            </div>
          )}

          {turns.map((t, i) => (
            <div key={i} className="flex flex-col gap-6">
              {/* User */}
              <div className="flex max-w-[680px] gap-3 self-end">
                <div className="rounded-xl rounded-br-sm bg-slate-900 px-4 py-3.5 text-sm leading-relaxed text-white">{t.question}</div>
              </div>

              {/* AI */}
              <div className="flex max-w-[720px] gap-3">
                <div className="mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md bg-blue-50">
                  <svg width="16" height="16" viewBox="0 0 28 28" fill="none" aria-hidden="true">
                    <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill="#2563EB" />
                  </svg>
                </div>
                <div className="flex min-w-0 flex-col gap-3">
                  {t.answer === null && t.error === null && (
                    <div className="rounded-xl rounded-tl-sm border border-slate-200 bg-slate-50 px-5 py-4 text-sm text-slate-500">
                      Thinking...
                    </div>
                  )}
                  {t.error && (
                    <div className="rounded-xl rounded-tl-sm border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">{t.error}</div>
                  )}
                  {t.answer && (
                    <>
                      <div className="rounded-xl rounded-tl-sm border border-slate-200 bg-slate-50 px-5 py-4 text-sm leading-relaxed text-slate-800">
                        <div className="mb-2 flex items-center gap-2">
                          {t.answer.grounded ? (
                            <span className="rounded bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-600">Grounded</span>
                          ) : (
                            <span className="rounded bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-600">No entitled sources</span>
                          )}
                        </div>
                        {t.answer.answer}
                      </div>
                      {t.answer.citations.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {t.answer.citations.map((c, j) => (
                            <span key={`${c.doc_id}-${c.chunk_index}`} className="flex items-center gap-1 rounded bg-slate-100 px-2.5 py-1 font-mono text-[11px] text-slate-600">
                              [{j + 1}] {c.doc_id} #chunk{c.chunk_index}
                            </span>
                          ))}
                        </div>
                      )}
                      <div className="flex items-center gap-2.5 rounded-md border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs">
                        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#D97706" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
                          <path d="M8 2l5 2v3.5c0 3-2 4.8-5 6-3-1.2-5-3-5-6V4l5-2z" />
                        </svg>
                        <span className="font-medium text-amber-800">HITL Review Required</span>
                        <div className="flex-1" />
                        <button className="rounded border border-amber-600 bg-white px-3.5 py-1 text-[11px] font-semibold text-amber-600">Approve</button>
                        <button className="rounded border border-slate-200 bg-white px-3.5 py-1 text-[11px] font-medium text-slate-500">Edit</button>
                      </div>
                    </>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Input */}
        <div className="border-t border-slate-200 bg-white px-6 py-4">
          <div className="flex items-end gap-2.5">
            <div className="flex-1">
              <label htmlFor="msg-input" className="sr-only">
                Message
              </label>
              <input
                id="msg-input"
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") send();
                }}
                placeholder="Ask Navigator anything..."
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
              />
            </div>
            <button
              onClick={send}
              disabled={loading || !input.trim()}
              aria-label="Send message"
              className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg bg-blue-600 hover:bg-blue-800 disabled:opacity-40"
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M14 2L7 9M14 2l-5 12-2-5-5-2 12-5z" />
              </svg>
            </button>
          </div>
        </div>
      </section>

      {/* Context panel */}
      <aside className="flex w-70 flex-shrink-0 flex-col border-l border-slate-200 bg-[#FAFBFC] text-[13px]">
        <div className="border-b border-slate-200 px-4 py-3.5 text-[13px] font-semibold text-slate-900">Context</div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1.5 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Trace ID</div>
          <div className="break-all rounded bg-slate-100 px-2 py-1.5 font-mono text-[11px] text-slate-600">
            {ctx?.trace_id ?? "awaiting a question"}
          </div>
        </div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1.5 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Grounding</div>
          <div className="flex items-center gap-2">
            <div className="h-1 flex-1 overflow-hidden rounded bg-slate-200">
              <div className={`h-full rounded ${ctx ? (ctx.grounded ? "w-full bg-emerald-600" : "w-1/4 bg-amber-600") : "w-0"}`} />
            </div>
            <span className={`text-xs font-semibold ${ctx ? (ctx.grounded ? "text-emerald-600" : "text-amber-600") : "text-slate-400"}`}>
              {ctx ? (ctx.grounded ? "Grounded" : "Ungrounded") : "-"}
            </span>
          </div>
        </div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1.5 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Model</div>
          <div className="font-mono text-xs text-slate-600">{ctx?.model_id ?? "-"}</div>
          <div className="mt-0.5 text-[11px] text-slate-400">Routed by Lighthouse Token Economics</div>
        </div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-2 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Guardrails</div>
          <div className="flex flex-col gap-1.5 text-xs text-slate-600">
            <div className="flex items-center gap-1.5">
              <GuardrailDot tone="pass" />
              PII filter — passed
            </div>
            <div className="flex items-center gap-1.5">
              <GuardrailDot tone="pass" />
              RBAC entitlement — verified
            </div>
            <div className="flex items-center gap-1.5">
              <GuardrailDot tone="pass" />
              CISO policy — compliant
            </div>
            <div className="flex items-center gap-1.5">
              <GuardrailDot tone="pending" />
              HITL review — pending
            </div>
          </div>
        </div>

        <div className="px-4 py-3.5">
          <div className="mb-2 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Sources</div>
          {ctx && ctx.citations.length > 0 ? (
            <div className="flex flex-col gap-2">
              {ctx.citations.map((c) => (
                <div key={`${c.doc_id}-${c.chunk_index}`} className="rounded-md border border-slate-200 bg-white px-2.5 py-2">
                  <div className="font-mono text-[11px] font-medium text-slate-900">{c.doc_id}</div>
                  <div className="mt-0.5 text-[10px] text-slate-400">Harbour · chunk {c.chunk_index}</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-slate-400">Entitled sources appear here after a grounded answer.</p>
          )}
        </div>
      </aside>
    </div>
  );
}
