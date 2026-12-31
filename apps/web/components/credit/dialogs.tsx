"use client";

import { type ReactNode, useState } from "react";

import type { Act } from "@/components/credit/ReviewScreen";
import { dollars, limitText } from "@/components/credit/words";
import { DocumentModal } from "@/components/DocumentModal";
import { Modal } from "@/components/Modal";
import { BUTTON } from "@/components/pages/status";
import type { CreditReview } from "@/lib/types";

export interface Source {
  doc: string;
  passage?: number;
}

const FIELD = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500";

interface DialogProps {
  title: string;
  facts?: ReactNode;
  why?: string | null;
  source: Source | null;
  editable: boolean;
  busy: boolean;
  exists: boolean;
  canAccept: boolean;
  canSave: boolean;
  onChange: (action: "accept" | "set" | "remove") => Promise<boolean>;
  onClose: () => void;
  children: ReactNode;
}

/** What was found and where, and what a person can do about it. */
function EntryDialog({ title, facts, why, source, editable, busy, exists, canAccept, canSave, onChange, onClose, children }: DialogProps) {
  const [showing, setShowing] = useState(false);
  if (showing && source) return <DocumentModal docId={source.doc} passage={source.passage} mark="where this was found" onClose={() => setShowing(false)} />;
  const send = async (action: "accept" | "set" | "remove") => {
    if (await onChange(action)) onClose();
  };
  return (
    <Modal
      title={title}
      onClose={onClose}
      footer={
        editable && (
          <>
            {exists && (
              <button onClick={() => send("remove")} disabled={busy} className="mr-auto rounded-md px-3 py-2 text-[13px] font-medium text-red-700 hover:bg-red-50 focus-visible:ring-2 focus-visible:ring-red-500">
                Remove
              </button>
            )}
            {canAccept && (
              <button onClick={() => send("accept")} disabled={busy} className={BUTTON.plain}>
                Accept as read
              </button>
            )}
            <button onClick={() => send("set")} disabled={busy || !canSave} className={BUTTON.main}>
              Save
            </button>
          </>
        )
      }
    >
      {why && <p className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-amber-900">{why}</p>}
      {facts}
      {source && (
        <button onClick={() => setShowing(true)} className="mt-1 max-w-full truncate rounded font-medium text-blue-700 hover:text-blue-900 focus-visible:ring-2 focus-visible:ring-blue-500">
          {source.passage === undefined ? `Open ${source.doc}` : `See it in ${source.doc}`}
        </button>
      )}
      {editable && <div className={exists ? "mt-5 border-t border-slate-100 pt-4" : ""}>{children}</div>}
    </Modal>
  );
}

const asSource = (x?: { doc_id: string | null; passage: number | null }): Source | null =>
  x?.doc_id ? { doc: x.doc_id, passage: x.passage ?? undefined } : null;

interface Props {
  review: CreditReview;
  editable: boolean;
  act: Act;
  busy: boolean;
  onClose: () => void;
}

export function FigureDialog({ review, figureKey, year, editable, act, busy, onClose }: Props & { figureKey: string; year: number }) {
  const f = review.figures.find((x) => x.key === figureKey && x.year === year);
  const [value, setValue] = useState("");
  return (
    <EntryDialog
      title={`${review.names[figureKey]}, ${year}`}
      why={f?.why}
      facts={
        f && (
          <p>
            <b className="font-semibold tabular-nums text-slate-900">${dollars(f.value)}</b>
            {f.printed ? `, printed as ${f.printed}${f.unit && f.unit !== "dollars" ? ` in ${f.unit}` : ""}.` : ", typed in by a person."}
          </p>
        )
      }
      source={asSource(f)}
      editable={editable}
      busy={busy}
      exists={!!f}
      canAccept={f?.state === "unsure"}
      canSave={!!value.trim()}
      onChange={(action) => act("PUT", "figures", { revision: review.revision, key: figureKey, year, action, value })}
      onClose={onClose}
    >
      <label htmlFor="figure-value" className="mb-1 block font-medium text-slate-900">
        {f ? "Correct amount, in dollars" : "Amount, in dollars"}
      </label>
      <input id="figure-value" autoFocus value={value} maxLength={40} onChange={(e) => setValue(e.target.value)} placeholder="48,210,000" className={FIELD} />
      <p className="mt-1 text-[12px] text-slate-500">The full amount, not in thousands. Put a loss in brackets.</p>
    </EntryDialog>
  );
}

export function LimitDialog({ review, id, editable, act, busy, onClose }: Props & { id: number | null }) {
  const x = review.limits.find((l) => l.id === id);
  const first = Object.keys(review.metrics)[0];
  const [metric, setMetric] = useState(x && x.metric in review.metrics ? x.metric : first);
  const [kind, setKind] = useState<"min" | "max">(x?.kind ?? "min");
  const [value, setValue] = useState("");
  return (
    <EntryDialog
      title={x ? x.name : "Add a limit"}
      why={x?.why}
      facts={
        x && (
          <p>
            <b className="font-semibold text-slate-900">{limitText(x)}</b>
            {x.condition ? `, ${x.condition}` : ""}
            {x.metric in review.metrics ? "" : ". This is not one of the ratios here, so a person has to check it."}
          </p>
        )
      }
      source={asSource(x)}
      editable={editable}
      busy={busy}
      exists={!!x}
      canAccept={x?.state === "unsure" && x.value !== null}
      canSave={!!value.trim()}
      onChange={(action) => act("PUT", "limits", { revision: review.revision, id, action, metric, kind, value })}
      onClose={onClose}
    >
      <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_110px_90px]">
        <label className="block font-medium text-slate-900">
          <span className="mb-1 block">{x ? "Change to" : "Ratio"}</span>
          <select value={metric} onChange={(e) => setMetric(e.target.value)} className={`${FIELD} font-normal`}>
            {Object.entries(review.metrics).map(([key, m]) => (
              <option key={key} value={key}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        <label className="block font-medium text-slate-900">
          <span className="mb-1 block">Must be</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as "min" | "max")} className={`${FIELD} font-normal`}>
            <option value="min">at least</option>
            <option value="max">at most</option>
          </select>
        </label>
        <label className="block font-medium text-slate-900">
          <span className="mb-1 block">Number</span>
          <input autoFocus={!x} value={value} maxLength={40} onChange={(e) => setValue(e.target.value)} placeholder="1.25" className={`${FIELD} font-normal`} />
        </label>
      </div>
    </EntryDialog>
  );
}
