"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";

import { DocumentModal } from "@/components/DocumentModal";
import { Modal } from "@/components/Modal";
import { Answer, LiveTurn, Question } from "@/components/notebook/Answer";
import { Composer } from "@/components/notebook/Composer";
import { Details } from "@/components/notebook/Details";
import { DocumentPicker } from "@/components/notebook/DocumentPicker";
import { NotebookList } from "@/components/notebook/NotebookList";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { ask, stopAnswer, useWorkspace } from "@/lib/answer";
import { queries } from "@/lib/queries";
import type { NotebookMessage, NotebookSummary } from "@/lib/types";

const STARTERS = ["Summarise the main points.", "What limits and deadlines apply?", "Who has to approve what?"];

const setActiveId = (activeId: string | null) => useWorkspace.setState({ activeId });

export function NavigatorWorkspace() {
  const { toast } = useToast();
  const qc = useQueryClient();
  const { activeId, live: pending, sending, stopping, details } = useWorkspace();
  const listQ = useQuery(queries.notebooks());
  const notebooks = listQ.data;
  const detailQ = useQuery({ ...queries.notebook(activeId ?? ""), enabled: activeId !== null });
  const detail = activeId ? detailQ.data : undefined;
  const [input, setInput] = useState("");
  const [titleDraft, setTitleDraft] = useState<string | null>(null); // null when not renaming
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [openDoc, setOpenDoc] = useState<{ id: string; passage?: number } | null>(null);
  // Follow the answer down as it grows, until the reader scrolls up to re-read something.
  const thread = useRef<HTMLDivElement | null>(null);
  const follow = useRef(false);

  const refreshList = () => qc.invalidateQueries({ queryKey: queries.notebooks().queryKey });

  async function createNotebook(docIds: string[] | null = null) {
    const r = await fetch("/api/notebooks", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ title: "Untitled notebook", doc_ids: docIds }),
    }).catch(() => null);
    if (!r?.ok) {
      toast("error", "Could not create a notebook. Is the stack running?");
      return;
    }
    const nb = (await r.json()) as NotebookSummary;
    await refreshList();
    setActiveId(nb.id);
  }

  // On arrival: ?doc= (from the catalog) starts a notebook on that document, and ?nb= (from the dashboard)
  // opens one. Otherwise the last one open, else the newest.
  const arrived = useRef(false);
  useEffect(() => {
    if (!notebooks || arrived.current) return;
    const params = new URLSearchParams(window.location.search);
    const doc = params.get("doc");
    if (doc) {
      arrived.current = true;
      window.history.replaceState(null, "", "/navigator"); // so a reload does not make another one
      void createNotebook([doc]);
      return;
    }
    const wanted = params.get("nb");
    const has = (id: string | null) => id !== null && notebooks.some((n) => n.id === id);
    if (wanted && !has(wanted) && listQ.isFetching) return; // it may be newer than the list in memory
    arrived.current = true;
    const lastOpen = useWorkspace.getState().activeId;
    setActiveId(has(wanted) ? wanted : has(lastOpen) ? lastOpen : (notebooks[0]?.id ?? null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notebooks, listQ.isFetching]);

  useEffect(() => {
    // Back on a notebook whose answer is still being written: carry on following it.
    follow.current = useWorkspace.getState().live?.nbId === activeId && useWorkspace.getState().sending;
    setTitleDraft(null);
  }, [activeId]);

  useEffect(() => {
    if (follow.current && thread.current) thread.current.scrollTop = thread.current.scrollHeight;
  }, [pending, detail]);

  async function send(question: string, everywhere = false) {
    if (!question || sending || !activeId) return;
    follow.current = true;
    const saved = await ask(qc, activeId, question, everywhere);
    // The reader may have gone to another page while it was being written.
    if (saved && window.location.pathname !== "/navigator") toast("success", "Your answer is ready in Navigator.");
  }

  async function patch(change: { title: string } | { doc_ids: string[] | null }, failed: string) {
    if (!activeId) return;
    const id = activeId;
    const r = await fetch(`/api/notebooks/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(change),
    }).catch(() => null);
    if (!r?.ok) {
      toast("error", failed);
      return;
    }
    qc.setQueryData(queries.notebook(id).queryKey, (d) => d && { ...d, ...change });
    await refreshList();
  }

  async function saveTitle() {
    const title = titleDraft?.trim();
    setTitleDraft(null);
    if (title && title !== detail?.title) await patch({ title }, "Could not rename the notebook.");
  }

  async function doDelete() {
    if (!activeId) return;
    setConfirmDelete(false);
    const r = await fetch(`/api/notebooks/${encodeURIComponent(activeId)}`, { method: "DELETE" }).catch(() => null);
    if (!r?.ok) {
      toast("error", "Could not delete the notebook.");
      return;
    }
    toast("success", "Notebook deleted.");
    qc.removeQueries({ queryKey: queries.notebook(activeId).queryKey });
    setActiveId(notebooks?.find((n) => n.id !== activeId)?.id ?? null);
    await refreshList();
  }

  const messages: NotebookMessage[] = detail?.messages ?? [];
  const lastAnswer = useMemo(() => messages.findLast((m) => m.role === "assistant") ?? null, [messages]);
  // The live turn steps aside in the same render that shows the saved one, so nothing flickers or doubles up.
  const live = pending?.nbId === activeId && !messages.some((m) => m.id === pending.savedId) ? pending : null;
  // The question is saved before the answer starts, so a reload part way may already show it.
  const last = messages.at(-1);
  const questionShown = last?.role === "user" && last.content === live?.question;
  const docIds = detail?.doc_ids ?? null;

  // The chosen documents did not have (all of) the last answer: offer to ask the same question everywhere.
  const lastQuestion = messages.at(-2);
  const lookWider =
    last?.role === "assistant" &&
    last.status === "answered" &&
    !last.grounded &&
    last.scope?.doc_ids &&
    lastQuestion?.role === "user" &&
    !sending
      ? () => void send(lastQuestion.content, true)
      : undefined;

  const toggleDetails = () => {
    const shown = details ?? window.matchMedia("(min-width: 1280px)").matches;
    useWorkspace.setState({ details: !shown });
  };

  return (
    <div className="relative flex min-h-0 flex-1">
      <NotebookList notebooks={notebooks} loading={listQ.isPending} activeId={activeId} onOpen={setActiveId} onNew={() => void createNotebook()} />

      <section aria-label="Conversation" className="flex min-h-0 min-w-0 flex-1 flex-col">
        {activeId && detail ? (
          <>
            <div className="flex items-center gap-2 border-b border-slate-200 px-6 py-2.5">
              {titleDraft !== null ? (
                <input
                  autoFocus
                  aria-label="Notebook title"
                  value={titleDraft}
                  onChange={(e) => setTitleDraft(e.target.value)}
                  onBlur={() => void saveTitle()}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") e.currentTarget.blur();
                    if (e.key === "Escape") setTitleDraft(null);
                  }}
                  className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-sm font-semibold text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                />
              ) : (
                <h2 className="min-w-0">
                  <button
                    onClick={() => setTitleDraft(detail.title)}
                    className="block max-w-full truncate rounded text-sm font-semibold text-slate-900 hover:text-blue-700 focus-visible:ring-2 focus-visible:ring-blue-500"
                    title="Click to rename"
                  >
                    {detail.title}
                  </button>
                </h2>
              )}
              <div className="flex-1" />
              <button
                onClick={toggleDetails}
                aria-controls="nb-details"
                className="flex-shrink-0 rounded-md px-2.5 py-1.5 text-[12px] font-medium text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-blue-500"
              >
                Details
              </button>
              <button
                onClick={() => setConfirmDelete(true)}
                aria-label="Delete notebook"
                title="Delete notebook"
                className="flex-shrink-0 rounded-md p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-600 focus-visible:ring-2 focus-visible:ring-blue-500"
              >
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
                  <path d="M2.5 4h11M6 4V2.5h4V4M4 4l.5 9h7l.5-9" />
                </svg>
              </button>
            </div>

            <div
              ref={thread}
              onScroll={(e) => {
                const el = e.currentTarget;
                follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
              }}
              className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6"
            >
              {messages.length === 0 && !live ? (
                <div className="m-auto flex w-full max-w-xl flex-col gap-5 py-8">
                  <div>
                    <p className="font-display text-xl font-semibold text-slate-900">What do you want to know?</p>
                    <p className="mt-1.5 text-[14px] leading-6 text-slate-600">
                      Answers come only from documents your roles can read, and show the passages they came from.
                    </p>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <button
                      onClick={() => docIds && void patch({ doc_ids: null }, "Could not change the documents.")}
                      aria-pressed={!docIds}
                      className={`rounded-xl border p-4 text-left focus-visible:ring-2 focus-visible:ring-blue-500 ${!docIds ? "border-blue-500 bg-blue-50" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"}`}
                    >
                      <span className="block text-[14px] font-semibold text-slate-900">All my documents</span>
                      <span className="mt-1 block text-[13px] leading-5 text-slate-600">Best when you do not know where the answer is.</span>
                    </button>
                    <button
                      onClick={() => setChoosing(true)}
                      aria-pressed={!!docIds}
                      className={`min-w-0 rounded-xl border p-4 text-left focus-visible:ring-2 focus-visible:ring-blue-500 ${docIds ? "border-blue-500 bg-blue-50" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"}`}
                    >
                      <span className="block truncate text-[14px] font-semibold text-slate-900">
                        {docIds ? docIds.join(", ") : "Only the ones I choose"}
                      </span>
                      <span className="mt-1 block text-[13px] leading-5 text-slate-600">
                        {docIds ? "Click to change." : "Best for one report, or to compare a few."}
                      </span>
                    </button>
                  </div>
                  {docIds && (
                    <div className="flex flex-wrap gap-2">
                      {STARTERS.map((q) => (
                        <button
                          key={q}
                          onClick={() => void send(q)}
                          disabled={sending}
                          className="rounded-full border border-slate-200 px-3 py-1.5 text-[13px] text-slate-700 hover:border-blue-300 hover:bg-blue-50 focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-50"
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 py-8">
                  {messages.map((m) =>
                    m.role === "user" ? (
                      <Question key={m.id} text={m.content} />
                    ) : (
                      <Answer
                        key={m.id}
                        message={m}
                        onOpen={(s) => setOpenDoc({ id: s.doc_id, passage: s.chunk_index })}
                        onSearchAll={m === last ? lookWider : undefined}
                      />
                    ),
                  )}
                  {live && <LiveTurn live={live} stopping={stopping} showQuestion={!questionShown} />}
                </div>
              )}
            </div>

            <Composer
              value={input}
              onChange={setInput}
              onSend={() => {
                const question = input.trim();
                if (!question || sending) return;
                setInput("");
                void send(question);
              }}
              onStop={stopAnswer}
              onChoose={() => setChoosing(true)}
              docIds={docIds}
              sending={sending}
              answering={live !== null && sending}
              stopping={stopping}
            />
          </>
        ) : listQ.isPending || (activeId && detailQ.isPending) ? (
          <div className="mx-auto w-full max-w-3xl p-6">
            <SkeletonLines rows={3} className="h-20" label="Loading the conversation" />
          </div>
        ) : activeId && detailQ.isError ? (
          <p role="alert" className="m-auto max-w-sm px-6 text-center text-sm text-red-700">
            Could not open this notebook. Pick another one, or try again in a moment.
          </p>
        ) : (
          <div className="m-auto max-w-sm px-6 text-center">
            <p className="text-sm leading-6 text-slate-600">
              A notebook keeps your questions, the answers, and the passages they came from.
            </p>
            <button onClick={() => void createNotebook()} className="mt-4 rounded-lg bg-blue-600 px-4 py-2 text-[13px] font-semibold text-white hover:bg-blue-800">
              Start a notebook
            </button>
          </div>
        )}
      </section>

      {activeId && detail && (
        <Details
          docIds={docIds}
          last={lastAnswer}
          onChoose={() => setChoosing(true)}
          onOpenDoc={(id) => setOpenDoc({ id })}
          onClose={toggleDetails}
          className={details === null ? "hidden xl:flex" : details ? "flex" : "hidden"}
        />
      )}

      {openDoc && <DocumentModal docId={openDoc.id} passage={openDoc.passage} onClose={() => setOpenDoc(null)} />}

      {choosing && detail && (
        <DocumentPicker
          chosen={docIds}
          onClose={() => setChoosing(false)}
          onSave={(ids) => {
            setChoosing(false);
            void patch({ doc_ids: ids }, "Could not change the documents.");
          }}
        />
      )}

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
              <button onClick={() => void doDelete()} className="rounded-md bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700">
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
