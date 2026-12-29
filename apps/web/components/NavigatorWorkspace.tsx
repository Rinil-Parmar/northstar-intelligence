"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { DocumentModal } from "@/components/DocumentModal";
import { Modal } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import type { NotebookDetail, NotebookMessage, NotebookSummary } from "@/lib/types";

function fmtWhen(iso: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const s = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (s < 60) return "just now";
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  if (d < 7) return `${d}d ago`;
  return new Date(iso).toLocaleDateString();
}

async function getJson<T>(url: string): Promise<T | null> {
  try {
    const r = await fetch(url, { cache: "no-store" });
    return r.ok ? ((await r.json()) as T) : null;
  } catch {
    return null;
  }
}

// Why a saved question has no answer.
const UNANSWERED: Record<string, string> = {
  blocked: "Blocked by a safety rule",
  halted: "Assistant stopped",
  throttled: "Paused: over budget or rate-limited",
  failed: "Not answered",
};

type Pending = { question: string; error: string | null };

export function NavigatorWorkspace() {
  const { toast } = useToast();
  const [notebooks, setNotebooks] = useState<NotebookSummary[] | null>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [detail, setDetail] = useState<NotebookDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [search, setSearch] = useState("");
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [openDoc, setOpenDoc] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    const list = await getJson<NotebookSummary[]>("/api/notebooks");
    setNotebooks(list ?? []);
    return list ?? [];
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    setLoadingDetail(true);
    const d = await getJson<NotebookDetail>(`/api/notebooks/${id}`);
    setDetail(d);
    setLoadingDetail(false);
  }, []);

  // First load: fetch notebooks and open the one named in ?nb= (from the dashboard), else the most recent.
  useEffect(() => {
    (async () => {
      const list = await loadList();
      const wanted = new URLSearchParams(window.location.search).get("nb");
      if (wanted && list.some((n) => n.id === wanted)) {
        setActiveId(wanted);
      } else if (list.length > 0) {
        setActiveId(list[0].id);
      }
    })();
  }, [loadList]);

  useEffect(() => {
    if (activeId) loadDetail(activeId);
    else setDetail(null);
  }, [activeId, loadDetail]);

  async function createNotebook(): Promise<string | null> {
    const r = await fetch("/api/notebooks", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ title: "Untitled notebook" }),
    });
    if (!r.ok) {
      toast("error", "Could not create a notebook. Is the stack running?");
      return null;
    }
    const nb = (await r.json()) as NotebookSummary;
    await loadList();
    setActiveId(nb.id);
    setPending(null);
    return nb.id;
  }

  async function send() {
    const question = input.trim();
    if (!question || sending) return;
    setInput("");
    setSending(true);
    let nbId = activeId;
    if (!nbId) {
      nbId = await createNotebook();
      if (!nbId) {
        setSending(false);
        return;
      }
    }
    setPending({ question, error: null });
    try {
      const r = await fetch(`/api/notebooks/${nbId}/ask`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok && !data?.detail?.saved) {
        const reasons = data?.detail?.reasons as string[] | undefined;
        setPending({ question, error: reasons?.join("; ") || `Request failed (${r.status})` });
      } else {
        setPending(null);
        await loadDetail(nbId);
        await loadList();
      }
    } catch {
      setPending({ question, error: "Could not reach the Navigator service. Is the local stack running?" });
    } finally {
      setSending(false);
    }
  }

  async function saveTitle() {
    setEditingTitle(false);
    const title = titleDraft.trim();
    if (!activeId || !title || title === detail?.title) return;
    const r = await fetch(`/api/notebooks/${activeId}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ title }),
    });
    if (r.ok) {
      setDetail((d) => (d ? { ...d, title } : d));
      await loadList();
    } else {
      toast("error", "Could not rename the notebook.");
    }
  }

  async function doDelete() {
    if (!activeId) return;
    setConfirmDelete(false);
    const r = await fetch(`/api/notebooks/${activeId}`, { method: "DELETE" });
    if (!r.ok) {
      toast("error", "Could not delete the notebook.");
      return;
    }
    toast("success", "Notebook deleted.");
    const list = await loadList();
    setActiveId(list.length > 0 ? list[0].id : null);
  }

  const shown = useMemo(() => {
    const list = notebooks ?? [];
    const q = search.trim().toLowerCase();
    return q ? list.filter((n) => n.title.toLowerCase().includes(q)) : list;
  }, [notebooks, search]);

  const messages: NotebookMessage[] = detail?.messages ?? [];
  const lastAnswer = useMemo(
    () => [...messages].reverse().find((m) => m.role === "assistant") ?? null,
    [messages],
  );
  const answered = lastAnswer && !UNANSWERED[lastAnswer.status] ? lastAnswer : null;

  return (
    <div className="flex min-h-0 flex-1">
      {/* Notebook list */}
      <aside className="flex w-70 flex-shrink-0 flex-col border-r border-slate-200 bg-[#FAFBFC]">
        <div className="flex flex-col gap-2 border-b border-slate-200 p-4">
          <button
            onClick={createNotebook}
            className="flex items-center justify-center gap-1.5 rounded-md bg-blue-600 py-2 text-xs font-semibold text-white hover:bg-blue-800"
          >
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#FFFFFF" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
              <path d="M7 2.5v9M2.5 7h9" />
            </svg>
            New notebook
          </button>
          <div className="relative">
            <label htmlFor="nb-search" className="sr-only">
              Search notebooks
            </label>
            <input
              id="nb-search"
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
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
          {notebooks === null ? (
            <div className="p-4 text-[11px] text-slate-400">Loading notebooks...</div>
          ) : shown.length === 0 ? (
            <div className="p-4 text-[11px] text-slate-400">
              {notebooks.length === 0 ? "No notebooks yet. Create one to begin." : "No notebooks match your search."}
            </div>
          ) : (
            shown.map((n) => (
              <button
                key={n.id}
                onClick={() => setActiveId(n.id)}
                className={`border-b border-slate-100 px-4 py-3.5 text-left ${
                  n.id === activeId ? "border-l-2 border-l-blue-600 bg-blue-50" : "hover:bg-slate-50"
                }`}
              >
                <div className={`truncate text-[13px] text-slate-900 ${n.id === activeId ? "font-semibold" : "font-medium"}`}>
                  {n.title}
                </div>
                <div className="mt-0.5 text-[11px] text-slate-400">
                  {n.message_count} {n.message_count === 1 ? "message" : "messages"} · {fmtWhen(n.updated_at)}
                </div>
              </button>
            ))
          )}
        </div>
      </aside>

      {/* Conversation */}
      <section className="flex min-h-0 min-w-0 flex-1 flex-col">
        {activeId && detail ? (
          <>
            <div className="flex items-center gap-3 border-b border-slate-100 px-6 py-3.5">
              {editingTitle ? (
                <input
                  autoFocus
                  value={titleDraft}
                  onChange={(e) => setTitleDraft(e.target.value)}
                  onBlur={saveTitle}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") saveTitle();
                    if (e.key === "Escape") setEditingTitle(false);
                  }}
                  className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-sm font-semibold text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                />
              ) : (
                <button
                  onClick={() => {
                    setTitleDraft(detail.title);
                    setEditingTitle(true);
                  }}
                  className="truncate text-sm font-semibold text-slate-900 hover:text-blue-700"
                  title="Click to rename"
                >
                  {detail.title}
                </button>
              )}
              <span className="flex-shrink-0 text-[11px] text-slate-400">
                {detail.message_count} {detail.message_count === 1 ? "message" : "messages"}
              </span>
              <div className="flex-1" />
              <button
                onClick={() => setConfirmDelete(true)}
                aria-label="Delete notebook"
                className="flex-shrink-0 rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
              >
                <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
                  <path d="M2.5 4h11M6 4V2.5h4V4M4 4l.5 9h7l.5-9" />
                </svg>
              </button>
            </div>

            <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto p-6">
              {messages.length === 0 && !pending && !loadingDetail && (
                <div className="m-auto max-w-sm text-center">
                  <p className="text-sm text-slate-500">
                    Ask Navigator to begin. Answers are grounded in the Harbour sources your role is entitled to, routed through Lighthouse, and saved to this notebook with their trace.
                  </p>
                </div>
              )}

              {messages.map((m) =>
                m.role === "user" ? (
                  <div key={m.id} className="flex max-w-[680px] gap-3 self-end">
                    <div className="rounded-xl rounded-br-sm bg-slate-900 px-4 py-3.5 text-sm leading-relaxed text-white">{m.content}</div>
                  </div>
                ) : (
                  <div key={m.id} className="flex max-w-[720px] gap-3">
                    <div className="mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md bg-blue-50">
                      <svg width="16" height="16" viewBox="0 0 28 28" fill="none" aria-hidden="true">
                        <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill="#2563EB" />
                      </svg>
                    </div>
                    <div className="flex min-w-0 flex-col gap-3">
                      <div className="rounded-xl rounded-tl-sm border border-slate-200 bg-slate-50 px-5 py-4 text-sm leading-relaxed text-slate-800">
                        <div className="mb-2 flex items-center gap-2">
                          {UNANSWERED[m.status] ? (
                            <span className="rounded bg-red-50 px-2 py-0.5 text-[10px] font-semibold text-red-700">{UNANSWERED[m.status]}</span>
                          ) : m.grounded ? (
                            <span className="rounded bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-600">Grounded</span>
                          ) : (
                            <span className="rounded bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-600">Not grounded in sources</span>
                          )}
                        </div>
                        {m.content}
                      </div>
                      {m.citations.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {m.citations.map((c, j) => (
                            <button
                              key={`${c.doc_id}-${c.chunk_index}`}
                              onClick={() => setOpenDoc(c.doc_id)}
                              title={`Open ${c.doc_id}`}
                              className="flex items-center gap-1 rounded bg-slate-100 px-2.5 py-1 font-mono text-[11px] text-slate-600 hover:bg-blue-50 hover:text-blue-700"
                            >
                              [{j + 1}] {c.doc_id} #chunk{c.chunk_index}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ),
              )}

              {/* In-flight turn */}
              {pending && (
                <div className="flex flex-col gap-6">
                  <div className="flex max-w-[680px] gap-3 self-end">
                    <div className="rounded-xl rounded-br-sm bg-slate-900 px-4 py-3.5 text-sm leading-relaxed text-white">{pending.question}</div>
                  </div>
                  <div className="flex max-w-[720px] gap-3">
                    <div className="mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md bg-blue-50">
                      <svg width="16" height="16" viewBox="0 0 28 28" fill="none" aria-hidden="true">
                        <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill="#2563EB" />
                      </svg>
                    </div>
                    {pending.error ? (
                      <div className="rounded-xl rounded-tl-sm border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">{pending.error}</div>
                    ) : (
                      <div className="rounded-xl rounded-tl-sm border border-slate-200 bg-slate-50 px-5 py-4 text-sm text-slate-500">Thinking...</div>
                    )}
                  </div>
                </div>
              )}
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
                  disabled={sending || !input.trim()}
                  aria-label="Send message"
                  className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg bg-blue-600 hover:bg-blue-800 disabled:opacity-40"
                >
                  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M14 2L7 9M14 2l-5 12-2-5-5-2 12-5z" />
                  </svg>
                </button>
              </div>
            </div>
          </>
        ) : (
          <div className="m-auto max-w-sm px-6 text-center">
            <p className="text-sm text-slate-500">
              {notebooks && notebooks.length === 0
                ? "Create a notebook to start a grounded, saved conversation with Navigator."
                : "Select a notebook, or create one, to begin."}
            </p>
            <button
              onClick={createNotebook}
              className="mt-4 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800"
            >
              New notebook
            </button>
          </div>
        )}
      </section>

      {/* Context panel */}
      <aside className="flex w-70 min-h-0 flex-shrink-0 flex-col overflow-y-auto border-l border-slate-200 bg-[#FAFBFC] text-[13px]">
        <div className="flex-shrink-0 border-b border-slate-200 px-4 py-3.5 text-[13px] font-semibold text-slate-900">Context</div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1.5 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Trace ID</div>
          <div className="break-all rounded bg-slate-100 px-2 py-1.5 font-mono text-[11px] text-slate-600">
            {lastAnswer?.trace_id ?? "awaiting a question"}
          </div>
          {lastAnswer?.trace_id && (
            <a
              href={`/observability?trace=${encodeURIComponent(lastAnswer.trace_id)}`}
              className="mt-1.5 inline-block text-[11px] font-medium text-blue-600 hover:text-blue-800"
            >
              Open in Observability →
            </a>
          )}
        </div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1.5 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Grounding</div>
          <div className="flex items-center gap-2">
            <div className="h-1 flex-1 overflow-hidden rounded bg-slate-200">
              <div className={`h-full rounded ${answered ? (answered.grounded ? "w-full bg-emerald-600" : "w-1/4 bg-amber-600") : "w-0"}`} />
            </div>
            <span className={`text-xs font-semibold ${answered ? (answered.grounded ? "text-emerald-600" : "text-amber-600") : "text-slate-400"}`}>
              {answered ? (answered.grounded ? "Grounded" : "Ungrounded") : "-"}
            </span>
          </div>
        </div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1.5 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Model</div>
          <div className="font-mono text-xs text-slate-600">{lastAnswer?.model_id ?? "-"}</div>
          <div className="mt-0.5 text-[11px] text-slate-400">Routed by Lighthouse Token Economics</div>
        </div>

        <div className="border-b border-slate-100 px-4 py-3.5">
          <div className="mb-1 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Controls</div>
          <p className="text-[11px] leading-relaxed text-slate-400">
            Every question goes through the Lighthouse guardrails and your Harbour entitlements. One that is refused is kept here with the reason.
          </p>
        </div>

        <div className="px-4 py-3.5">
          <div className="mb-2 text-[10px] font-medium uppercase tracking-[0.5px] text-slate-400">Sources</div>
          {lastAnswer && lastAnswer.citations.length > 0 ? (
            <div className="flex flex-col gap-2">
              {lastAnswer.citations.map((c) => (
                <button
                  key={`${c.doc_id}-${c.chunk_index}`}
                  onClick={() => setOpenDoc(c.doc_id)}
                  title={`Open ${c.doc_id}`}
                  className="group rounded-md border border-slate-200 bg-white px-2.5 py-2 text-left hover:border-blue-300 hover:bg-blue-50"
                >
                  <div className="font-mono text-[11px] font-medium text-slate-900 group-hover:text-blue-700">{c.doc_id}</div>
                  <div className="mt-0.5 text-[10px] text-slate-400">Harbour · chunk {c.chunk_index} · open →</div>
                </button>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-slate-400">Entitled sources appear here after a grounded answer.</p>
          )}
        </div>
      </aside>

      {openDoc && <DocumentModal docId={openDoc} onClose={() => setOpenDoc(null)} />}

      {confirmDelete && detail && (
        <Modal
          title={`Delete "${detail.title}"?`}
          subtitle="This notebook and its saved messages"
          tone="danger"
          onClose={() => setConfirmDelete(false)}
          footer={
            <>
              <button onClick={() => setConfirmDelete(false)} className="rounded-md border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50">
                Cancel
              </button>
              <button onClick={doDelete} className="rounded-md bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700">
                Delete notebook
              </button>
            </>
          }
        >
          This permanently deletes the notebook and every message in it. This cannot be undone.
        </Modal>
      )}
    </div>
  );
}
