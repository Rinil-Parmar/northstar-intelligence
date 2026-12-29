"use client";

import type { NotebookMessage } from "@/lib/types";

/** The side panel: what this notebook answers from, and how its last answer was made. */
export function Details({
  docIds,
  last,
  onChoose,
  onOpenDoc,
  onClose,
  className,
}: {
  docIds: string[] | null;
  last: NotebookMessage | null;
  onChoose: () => void;
  onOpenDoc: (docId: string) => void;
  onClose: () => void;
  className: string;
}) {
  const read = last?.scope?.documents.filter((d) => d.read > 0) ?? [];
  return (
    // Beside the conversation on a wide screen, over it on a narrow one.
    <aside
      id="nb-details"
      aria-label="Notebook details"
      className={`w-72 min-h-0 flex-shrink-0 flex-col gap-6 overflow-y-auto border-l border-slate-200 bg-[#FAFBFC] p-4 text-[13px] max-xl:absolute max-xl:inset-y-0 max-xl:right-0 max-xl:z-20 max-xl:shadow-xl ${className}`}
    >
      <button
        onClick={onClose}
        className="self-end rounded px-1.5 py-0.5 text-[12px] font-medium text-slate-600 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-blue-500 xl:hidden"
      >
        Close
      </button>
      <section>
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-semibold text-slate-900">Documents</h2>
          <button onClick={onChoose} className="rounded px-1.5 py-0.5 text-[12px] font-medium text-blue-700 hover:bg-blue-50 focus-visible:ring-2 focus-visible:ring-blue-500">
            {docIds ? "Change" : "Choose"}
          </button>
        </div>
        {docIds ? (
          <ul className="flex flex-col gap-1.5">
            {docIds.map((id) => (
              <li key={id}>
                <button
                  onClick={() => onOpenDoc(id)}
                  title={`Open ${id}`}
                  className="w-full truncate rounded-lg border border-slate-200 bg-white px-3 py-2 text-left font-medium text-slate-800 hover:border-blue-300 hover:bg-blue-50 focus-visible:ring-2 focus-visible:ring-blue-500"
                >
                  {id}
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="leading-5 text-slate-600">Answers come from every document your roles can read. Choose some to keep this notebook to those.</p>
        )}
      </section>

      {last && (
        <section>
          <h2 className="mb-2 font-semibold text-slate-900">Last answer</h2>
          <dl className="flex flex-col gap-3">
            {read.length > 0 && (
              <div>
                <dt className="mb-1 text-[12px] text-slate-500">Read for it</dt>
                <dd>
                  <ul className="flex flex-col gap-1">
                    {read.map((d) => (
                      <li key={d.doc_id} className="flex items-baseline justify-between gap-3">
                        <button onClick={() => onOpenDoc(d.doc_id)} title={`Open ${d.doc_id}`} className="min-w-0 truncate text-left text-slate-800 hover:text-blue-700 hover:underline">
                          {d.doc_id}
                        </button>
                        <span className="flex-shrink-0 text-[12px] tabular-nums text-slate-500">
                          {d.read === d.total ? `all ${d.total}` : `${d.read} of ${d.total}`}
                        </span>
                      </li>
                    ))}
                  </ul>
                </dd>
              </div>
            )}
            <div>
              <dt className="mb-1 text-[12px] text-slate-500">Model</dt>
              <dd className="text-slate-800">{last.model_id ?? "None was used"}</dd>
            </div>
            {last.trace_id && (
              <div>
                <dt className="mb-1 text-[12px] text-slate-500">Trace</dt>
                <dd>
                  <span className="block break-all font-mono text-[12px] text-slate-600">{last.trace_id}</span>
                  <a href={`/observability?trace=${encodeURIComponent(last.trace_id)}`} className="mt-1 inline-block text-[12px] font-medium">
                    Open in Observability
                  </a>
                </dd>
              </div>
            )}
          </dl>
        </section>
      )}

      <p className="text-[12px] leading-5 text-slate-500">
        Every question passes the Lighthouse safety rules and your document access. One that is refused stays here with the reason.
      </p>
    </aside>
  );
}
