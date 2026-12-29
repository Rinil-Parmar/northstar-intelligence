"use client";

import { useMemo } from "react";

import { AnswerText, notFound, type Source, sourcesOf } from "@/components/notebook/AnswerText";
import { useToast } from "@/components/Toast";
import type { LiveAnswer } from "@/lib/answer";
import type { NotebookMessage } from "@/lib/types";

// Why a saved question has no answer.
const UNANSWERED: Record<string, string> = {
  blocked: "Blocked by a safety rule",
  halted: "Assistant stopped",
  throttled: "Paused: over budget or rate-limited",
  failed: "Not answered",
};

const plural = (n: number, thing: string) => `${n} ${thing}${n === 1 ? "" : "s"}`;

/** How far to trust an answer, in a few words. */
function verdict(m: NotebookMessage): { text: string; tone: string } {
  if (UNANSWERED[m.status]) return { text: UNANSWERED[m.status], tone: "bg-red-50 text-red-700" };
  if (m.status === "stopped") return { text: "Stopped early, not checked against sources", tone: "bg-slate-100 text-slate-700" };
  if (m.grounded) return { text: "Backed by your documents", tone: "bg-emerald-50 text-emerald-800" };
  if (m.partial) return { text: "Partly answered", tone: "bg-amber-50 text-amber-800" };
  if (/not in your documents/i.test(m.content) || m.model_id === null) return { text: notFound(!!m.scope?.doc_ids), tone: "bg-amber-50 text-amber-800" };
  return { text: "No source given, check before you use it", tone: "bg-amber-50 text-amber-800" };
}

function Mark() {
  return (
    <div className="mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md bg-blue-50">
      <svg width="16" height="16" viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill="#2563EB" />
      </svg>
    </div>
  );
}

export function Question({ text }: { text: string }) {
  return (
    <div className="max-w-[85%] self-end whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-slate-100 px-4 py-2.5 text-[15px] leading-7 text-slate-900">
      {text}
    </div>
  );
}

/** What an answer could not read, when that matters to the person reading it. */
function ReadingNotes({ scope }: { scope: NonNullable<NotebookMessage["scope"]> }) {
  const cut = scope.doc_ids ? scope.documents.filter((d) => d.read < d.total) : [];
  if (!cut.length && !scope.unavailable.length) return null;
  return (
    <ul className="flex flex-col gap-1 text-[13px] leading-5 text-slate-600">
      {cut.map((d) => (
        <li key={d.doc_id}>
          <span className="font-medium text-slate-800">{d.doc_id}</span> is long, so this answer read the {d.read} of its {d.total} passages
          closest to your question.
        </li>
      ))}
      {scope.unavailable.length > 0 && (
        <li className="text-amber-800">
          Not available to you any more, so left out: <span className="font-medium">{scope.unavailable.join(", ")}</span>.
        </li>
      )}
    </ul>
  );
}

export function Answer({
  message: m,
  onOpen,
  onSearchAll,
}: {
  message: NotebookMessage;
  onOpen: (s: Source) => void;
  onSearchAll?: () => void; // offered when the chosen documents did not have the answer
}) {
  const { toast } = useToast();
  const sources = useMemo(() => sourcesOf(m.content, m.citations), [m.content, m.citations]);
  const { text, tone } = verdict(m);
  const read = m.scope?.documents.filter((d) => d.read > 0) ?? [];

  async function copy() {
    const list = sources.map((s) => `[${s.label}] ${s.doc_id}, passage ${s.chunk_index + 1}`);
    const body = m.content.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (part) =>
      (part.match(/\d+/g) ?? []).map((n) => sources.find((s) => s.number === Number(n))).map((s) => (s ? `[${s.label}]` : "")).join(""),
    );
    try {
      await navigator.clipboard.writeText([body, ...(list.length ? ["", "Sources:", ...list] : [])].join("\n"));
      toast("success", "Answer copied with its sources.");
    } catch {
      toast("error", "Your browser did not allow copying.");
    }
  }

  return (
    <article className="flex gap-3">
      <Mark />
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        {UNANSWERED[m.status] ? (
          <p className="text-[15px] leading-7 text-slate-800">{m.content}</p>
        ) : (
          m.content && <AnswerText text={m.content} sources={sources} limited={!!m.scope?.doc_ids} onOpen={onOpen} />
        )}

        {sources.length > 0 && (
          <ul aria-label="Sources" className="flex flex-wrap gap-2">
            {sources.map((s) => (
              <li key={s.label} className="min-w-0 max-w-full">
                <button
                  onClick={() => onOpen(s)}
                  className="flex max-w-full items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-left text-[12px] text-slate-700 hover:border-blue-300 hover:bg-blue-50 focus-visible:ring-2 focus-visible:ring-blue-500"
                >
                  <span className="flex h-[18px] min-w-[18px] items-center justify-center rounded bg-blue-50 px-1 text-[11px] font-semibold tabular-nums text-blue-700">
                    {s.label}
                  </span>
                  <span className="truncate font-medium">{s.doc_id}</span>
                  <span className="flex-shrink-0 text-slate-500">passage {s.chunk_index + 1}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        {m.scope && <ReadingNotes scope={m.scope} />}

        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-[12px] text-slate-500">
          <span className={`rounded-full px-2.5 py-1 font-medium ${tone}`}>{text}</span>
          {read.length > 0 && (
            <span>
              Read {plural(read.reduce((n, d) => n + d.read, 0), "passage")} from {plural(read.length, "document")}
            </span>
          )}
          {m.trace_id && (
            <a href={`/observability?trace=${encodeURIComponent(m.trace_id)}`} className="font-medium">
              View trace
            </a>
          )}
          {m.content && (
            <button onClick={copy} className="font-medium text-slate-600 hover:text-slate-900">
              Copy
            </button>
          )}
          {onSearchAll && (
            <button
              onClick={onSearchAll}
              className="rounded-md border border-blue-200 bg-white px-2.5 py-1 font-semibold text-blue-700 hover:bg-blue-50 focus-visible:ring-2 focus-visible:ring-blue-500"
            >
              Search all my documents
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

const nothing: Source[] = [];

/** The answer while it is being written. */
export function LiveTurn({ live, stopping, showQuestion }: { live: LiveAnswer; stopping: boolean; showQuestion: boolean }) {
  const status = stopping ? "Stopping..." : live.savedId ? "Saving..." : live.text ? "Writing..." : live.progress;
  return (
    <>
      {showQuestion && <Question text={live.question} />}
      <div className="flex gap-3">
        <Mark />
        {live.error ? (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {live.error}
          </div>
        ) : (
          <div className="flex min-w-0 flex-1 flex-col gap-3">
            {live.text && (
              <div aria-live="polite">
                <AnswerText text={live.text} sources={nothing} onOpen={() => {}} />
              </div>
            )}
            <div role="status" className="flex items-center gap-2 text-[13px] leading-7 text-slate-500">
              <span aria-hidden="true" className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-600 motion-reduce:animate-none" />
              {status}
            </div>
          </div>
        )}
      </div>
    </>
  );
}
