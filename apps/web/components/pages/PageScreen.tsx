"use client";

import { useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useRef, useState } from "react";

import { MEMO_STEPS, MemoDialog, MemoWarnings, ReviewLink, useMemoDraft } from "@/components/credit/memo";
import { ReadFailed, Reading as Working } from "@/components/credit/Reading";
import { DocumentModal } from "@/components/DocumentModal";
import { Modal } from "@/components/Modal";
import { DocumentPicker } from "@/components/notebook/DocumentPicker";
import { BUTTON, EVENT_WORDS, StatusTag, when } from "@/components/pages/status";
import { SkeletonLines } from "@/components/Skeleton";
import { useToast } from "@/components/Toast";
import { type Draft, type SaveState, usePageSave } from "@/lib/page-save";
import { saveFile } from "@/lib/download";
import { ApiError, queries, refreshPages } from "@/lib/queries";
import type { PageDetail } from "@/lib/types";
import { useLive } from "@/lib/use-live";

// The editor is a large download, so only this screen loads it.
const loading = () => (
  <div className="p-10">
    <SkeletonLines rows={6} className="h-5" label="Loading the text" />
  </div>
);
const ReadText = dynamic(() => import("@/components/pages/RichText").then((m) => m.ReadText), { ssr: false, loading });
const WriteText = dynamic(() => import("@/components/pages/RichText").then((m) => m.WriteText), { ssr: false, loading });

type Act = (step: string, body?: unknown, done?: string) => Promise<boolean>;

export function PageScreen({ id, version, roles }: { id: string; version: number | null; roles: string[] }) {
  const { toast } = useToast();
  const qc = useQueryClient();
  const router = useRouter();
  const { data: page, isError, error } = useLive(queries.page(id, version));
  const [busy, setBusy] = useState(false);
  const [opened, setOpened] = useState(0); // goes up to start the editor again from the saved text
  const memo = useMemoDraft(page?.memo?.review_id ?? "");

  async function reload() {
    await qc.invalidateQueries({ queryKey: ["page", id] });
    setOpened((n) => n + 1);
  }

  const act: Act = async (step, body = {}, done) => {
    setBusy(true);
    try {
      const url = `/api/pages/${encodeURIComponent(id)}`;
      const r = await (step === "delete"
        ? fetch(url, { method: "DELETE" })
        : fetch(`${url}/${step}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }));
      const data = await r.json().catch(() => ({}));
      if (!r.ok) {
        toast("error", data?.detail?.reasons?.[0] ?? "That did not work. Try again.");
        if (r.status === 409) await reload();
        return false;
      }
      if (done) toast("success", done);
      void refreshPages(qc);
      const returned = step === "decide" && (body as { action?: string }).action === "return";
      if (data.page_deleted || returned) router.push("/navigator/pages"); // it is a private draft again, or gone
      else if (step === "new-version" || step === "delete") {
        await reload();
        router.replace(`/navigator/pages/${id}`);
      } else await reload();
      return true;
    } catch {
      toast("error", "Could not reach the server. Try again.");
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (isError) {
    return (
      <div role="alert" className="m-auto max-w-md px-6 text-center">
        <p className="text-sm leading-6 text-slate-700">
          {(error instanceof ApiError && error.reason) || "This page could not be opened. Try again in a moment."}
        </p>
        <Link href="/navigator/pages" className="mt-3 inline-block text-[13px] font-medium">
          Back to all pages
        </Link>
      </div>
    );
  }
  if (!page) {
    return (
      <div className="mx-auto w-full max-w-3xl p-10">
        <SkeletonLines rows={6} className="h-8" label="Opening the page" />
      </div>
    );
  }
  if (memo.drafting) {
    return (
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto my-6 w-full max-w-3xl rounded-lg border border-slate-200 bg-white p-6">
          <Working docs={memo.drafting} steps={MEMO_STEPS} />
        </div>
      </div>
    );
  }
  async function redraft(docs: string[], extra: string[]) {
    await memo.draft(docs, extra);
    await reload(); // also after a failure, because the text on the screen was put away meanwhile
  }
  const View = page.mine && page.status === "draft" ? Editing : Reading;
  return <View key={`${page.version}-${page.status}-${opened}`} page={page} act={act} busy={busy} roles={roles} reload={reload} redraft={redraft} failed={memo.failed} />;
}

interface ViewProps {
  page: PageDetail;
  act: Act;
  busy: boolean;
  roles: string[];
  reload: () => Promise<void>;
  redraft: (docs: string[], extra: string[]) => Promise<void>; // of a credit memo
  failed: string | null; // why the last redraft did not work
}

/** The bar on top, the sheet with the text, and the facts beside it. */
function Layout({ page, busy, notice, warnings, actions, children, side }: { page: PageDetail; busy: boolean; notice?: ReactNode; warnings?: ReactNode; actions: ReactNode; children: ReactNode; side: ReactNode }) {
  return (
    <>
      <div className="flex flex-shrink-0 flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-2.5">
        <Link href="/navigator/pages" className="text-[13px] font-medium">
          All pages
        </Link>
        <span aria-hidden="true" className="h-4 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-600">Version {page.version}</span>
        <StatusTag status={page.status} returned={page.status === "draft" && page.note !== null} />
        <div className="ml-auto flex flex-wrap items-center gap-2">{actions}</div>
      </div>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto grid w-full max-w-6xl gap-6 px-6 py-6 lg:grid-cols-[minmax(0,1fr)_280px]">
          <div className="min-w-0">
            {notice}
            {warnings}
            {/* Nothing can be typed while a step is on its way, because it would not be part of it. */}
            <article inert={busy} className="rounded-lg border border-slate-200 bg-white">
              {children}
            </article>
          </div>
          <aside aria-label="About this page" className="flex flex-col gap-6 text-[13px]">
            {side}
            <History page={page} />
          </aside>
        </div>
      </div>
    </>
  );
}

function Notice({ tone, children }: { tone: "amber" | "red" | "blue"; children: ReactNode }) {
  const look = { amber: "border-amber-200 bg-amber-50 text-amber-900", red: "border-red-200 bg-red-50 text-red-800", blue: "border-blue-200 bg-blue-50 text-blue-900" };
  return <div className={`mb-4 rounded-lg border px-4 py-3 text-[13px] leading-5 ${look[tone]}`}>{children}</div>;
}

function Side({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section>
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-[13px] font-semibold text-slate-900">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

function Sources({ docIds, onChoose }: { docIds: string[]; onChoose?: () => void }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Side
      title="Source documents"
      action={onChoose && <button onClick={onChoose} className="text-[13px] font-medium text-blue-700 hover:text-blue-900">{docIds.length ? "Change" : "Add"}</button>}
    >
      {docIds.length > 0 && (
        <ul className="mb-2 flex flex-col gap-1.5">
          {docIds.map((d) => (
            <li key={d}>
              <button onClick={() => setOpen(d)} className="w-full truncate rounded-md border border-slate-200 bg-white px-3 py-2 text-left text-slate-800 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-blue-500">
                {d}
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="leading-5 text-slate-600">
        {docIds.length ? "Only people who can read all of these can open this page." : onChoose ? "Add the documents you are writing from. The page is then open only to people who can read them all." : "None listed."}
      </p>
      {open && <DocumentModal docId={open} onClose={() => setOpen(null)} />}
    </Side>
  );
}

function History({ page }: { page: PageDetail }) {
  return (
    <Side title="History">
      <ol className="flex flex-col gap-3">
        {[...page.history].reverse().map((e, i) => (
          <li key={i} className="border-l-2 border-slate-200 pl-3 leading-5">
            <div className="font-medium text-slate-800">
              {EVENT_WORDS[e.event]}
              {page.versions.length > 1 && <span className="font-normal text-slate-500"> · version {e.version}</span>}
            </div>
            <div className="break-words text-[12px] text-slate-500">
              {e.actor}, {when(e.at)}
            </div>
            {e.note && <div className="mt-0.5 break-words text-slate-700">{e.note}</div>}
          </li>
        ))}
      </ol>
      {page.versions.length > 1 && (
        <div className="mt-4 flex flex-wrap gap-1.5">
          {page.versions.map((v) =>
            v.number === page.version ? (
              <span key={v.number} aria-current="page" className="rounded border border-slate-900 bg-slate-900 px-2 py-1 text-[12px] font-medium text-white">
                Version {v.number}
              </span>
            ) : (
              <Link key={v.number} href={`/navigator/pages/${page.id}?version=${v.number}`} className="rounded border border-slate-200 bg-white px-2 py-1 text-[12px] font-medium">
                Version {v.number}
              </Link>
            ),
          )}
        </div>
      )}
    </Side>
  );
}

// --- Writing a draft ---

const SAVE_WORDS: Record<SaveState["is"], string> = { saved: "Saved", saving: "Saving...", failed: "Not saved", conflict: "Not saved" };

function Editing({ page, act, busy, roles, reload, redraft, failed }: ViewProps) {
  const { state, privateData, toWrite, change, flush, revision } = usePageSave(page.id, page.revision, page.private, page.memo?.to_write);
  const [draft, setDraft] = useState<Draft>({
    title: page.title === "Untitled page" ? "" : page.title,
    body: page.body,
    doc_ids: page.doc_ids,
    team: page.team,
  });
  const [choosing, setChoosing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [again, setAgain] = useState(false); // asking about a new draft of the memo
  const { memo } = page;

  const latest = useRef(draft); // two edits can arrive before the screen is drawn again
  const edit = (part: Partial<Draft>) => {
    latest.current = { ...latest.current, ...part };
    setDraft(latest.current);
    change(latest.current);
  };

  async function submit() {
    if (!(await flush())) return; // the reason is already on the screen
    await act("submit", { revision: revision.current }, "Sent for review.");
  }

  return (
    <Layout
      page={page}
      busy={busy}
      actions={
        <>
          <span role="status" className={`text-[12px] ${state.is === "saved" || state.is === "saving" ? "text-slate-500" : "font-semibold text-red-700"}`}>
            {SAVE_WORDS[state.is]}
          </span>
          <button onClick={() => setDeleting(true)} disabled={busy} className={BUTTON.plain}>
            Delete draft
          </button>
          <button onClick={submit} disabled={busy || state.is === "conflict"} className={BUTTON.main}>
            Send for review
          </button>
        </>
      }
      notice={
        <>
          {failed && (
            <div className="mb-4">
              <ReadFailed reason={failed} what="The memo was not drafted again." />
            </div>
          )}
          {memo && !memo.current && (
            <Notice tone="red">
              <div className="flex flex-wrap items-center gap-3">
                <span className="min-w-0 flex-1">
                  <b className="font-semibold">The figures may be old.</b> The credit review was changed after this memo was drafted. Confirm{" "}
                  <ReviewLink id={memo.review_id}>the review</ReviewLink>, then draft the memo again.
                </span>
                <button onClick={() => setAgain(true)} className={BUTTON.plain}>
                  Draft again
                </button>
              </div>
            </Notice>
          )}
          {page.note && (
            <Notice tone="red">
              <b className="font-semibold">{page.decided_by} sent this back.</b> {page.note}
            </Notice>
          )}
          {(state.is === "failed" || state.is === "conflict") && (
            <Notice tone="red">
              <div role="alert" className="flex flex-wrap items-center gap-3">
                <span className="min-w-0 flex-1">
                  {state.reason} {state.is === "conflict" ? "Copy anything you want to keep first." : "Your text is still here."}
                </span>
                <button onClick={() => void (state.is === "conflict" ? reload() : flush())} className={BUTTON.plain}>
                  {state.is === "conflict" ? "Reload the saved text" : "Try again"}
                </button>
              </div>
            </Notice>
          )}
          {privateData.length > 0 && (
            <Notice tone="amber">This page contains {privateData.join(" and ")}. Remove it before you send the page for review.</Notice>
          )}
        </>
      }
      side={
        <>
          {memo && (
            <Side
              title="Still to write"
              action={
                <button onClick={() => setAgain(true)} className="text-[13px] font-medium text-blue-700 hover:text-blue-900">
                  Draft again
                </button>
              }
            >
              {toWrite.length > 0 ? (
                <ul className="flex list-disc flex-col gap-1 pl-4 leading-5 text-slate-800">
                  {toWrite.map((h) => (
                    <li key={h}>{h}</li>
                  ))}
                </ul>
              ) : (
                <p className="leading-5 text-slate-700">Every part only you can write has text.</p>
              )}
              <p className="mt-2 leading-5 text-slate-600">
                Drafted from <ReviewLink id={memo.review_id}>this credit review</ReviewLink>.
              </p>
            </Side>
          )}
          <Sources docIds={draft.doc_ids} onChoose={memo ? undefined : () => setChoosing(true)} />
          {draft.doc_ids.length === 0 && (
            <Side title="Who can read it">
              <p className="mb-2 leading-5 text-slate-600">With no source documents, choose which of your teams can read this page.</p>
              <fieldset className="flex flex-col gap-1.5">
                <legend className="sr-only">Teams</legend>
                {roles.map((r) => (
                  <label key={r} className="flex items-center gap-2 text-slate-800">
                    <input
                      type="checkbox"
                      checked={draft.team.includes(r)}
                      onChange={(e) => edit({ team: e.target.checked ? [...draft.team, r] : draft.team.filter((t) => t !== r) })}
                      className="h-4 w-4 accent-blue-600"
                    />
                    {r}
                  </label>
                ))}
              </fieldset>
            </Side>
          )}
        </>
      }
    >
      <input
        aria-label="Page title"
        value={draft.title}
        maxLength={200}
        placeholder="Page title"
        autoFocus={!draft.title}
        onChange={(e) => edit({ title: e.target.value })}
        className="w-full rounded-t-lg px-10 pb-3 pt-7 font-display text-2xl font-semibold text-slate-900 outline-none placeholder:text-slate-400 max-sm:px-5"
      />
      <WriteText body={page.body} onChange={(body) => edit({ body })} />

      {choosing && (
        <DocumentPicker
          chosen={draft.doc_ids}
          subtitle="The page will be open only to people who can read all of these"
          nullLabel="No source documents"
          onClose={() => setChoosing(false)}
          onSave={(ids) => {
            setChoosing(false);
            edit({ doc_ids: ids ?? [] });
          }}
        />
      )}
      {again && memo && (
        <MemoDialog
          again
          docs={page.doc_ids.filter((d) => !memo.extra_docs.includes(d))}
          extraDocs={memo.extra_docs}
          onClose={() => setAgain(false)}
          onDraft={async (extra) => {
            setAgain(false);
            if (await flush()) await redraft(page.doc_ids.filter((d) => !memo.extra_docs.includes(d)), extra);
          }}
        />
      )}
      {deleting && (
        <Modal
          title="Delete this draft?"
          tone="danger"
          onClose={() => setDeleting(false)}
          footer={
            <>
              <button onClick={() => setDeleting(false)} className={BUTTON.plain}>
                Keep it
              </button>
              <button
                onClick={async () => {
                  setDeleting(false);
                  await flush();
                  await act("delete", undefined, "Draft deleted.");
                }}
                className={BUTTON.danger}
              >
                Delete draft
              </button>
            </>
          }
        >
          {page.version > 1 ? "The changes in this draft are lost. The approved version stays as it is." : "The text is lost. This cannot be undone."}
        </Modal>
      )}
    </Layout>
  );
}

// --- Reading, and signing off ---

function DownloadPdf({ page }: { page: ViewProps["page"] }) {
  const { toast } = useToast();
  const [making, setMaking] = useState(false);

  async function download() {
    setMaking(true);
    try {
      await saveFile(await fetch(`/api/pages/${encodeURIComponent(page.id)}/pdf?version=${page.version}`, { cache: "no-store" }), "page.pdf");
    } catch (e) {
      toast("error", (e instanceof Error && e.message) || "The PDF could not be made. Try again.");
    } finally {
      setMaking(false);
    }
  }

  return (
    <button onClick={download} disabled={making} className={BUTTON.plain}>
      {making ? "Making the PDF..." : "Download PDF"}
    </button>
  );
}

function Reading({ page, act, busy, roles }: ViewProps) {
  const [deciding, setDeciding] = useState<"approve" | "return" | null>(null);
  const [note, setNote] = useState("");
  const newest = page.versions[page.versions.length - 1].number;
  const approvedNow = page.versions.filter((v) => v.status === "approved").at(-1)?.number;
  const canEdit = page.mine && page.status === "approved" && page.version === newest;
  const { memo } = page;

  return (
    <Layout
      page={page}
      busy={busy}
      actions={
        <>
          {page.can_decide && (
            <>
              <button onClick={() => setDeciding("return")} disabled={busy} className={BUTTON.plain}>
                Send back
              </button>
              <button onClick={() => setDeciding("approve")} disabled={busy || page.memo?.current === false} className={BUTTON.main}>
                Approve
              </button>
            </>
          )}
          {page.mine && page.status === "in_review" && (
            <button onClick={() => void act("withdraw", {}, "It is a draft again.")} disabled={busy} className={BUTTON.plain}>
              Take back to edit
            </button>
          )}
          {page.status === "approved" && <DownloadPdf page={page} />}
          {canEdit && (
            <button onClick={() => void act("new-version")} disabled={busy} className={BUTTON.main}>
              Write a new version
            </button>
          )}
        </>
      }
      warnings={
        memo && (
          <>
            {!memo.current && (
              <Notice tone={page.status === "approved" ? "amber" : "red"}>
                <b className="font-semibold">The figures may be old.</b> <ReviewLink id={memo.review_id}>The credit review</ReviewLink> was changed
                after this memo was {page.status === "approved" ? "approved. The memo is kept as it was signed." : "drafted, so it cannot be approved. Send it back."}
              </Notice>
            )}
            {page.status === "in_review" && <MemoWarnings memo={memo} />}
          </>
        )
      }
      notice={
        page.can_decide ? (
          <Notice tone="amber">
            <b className="font-semibold">{page.owner} asked for approval.</b>{" "}
            {memo
              ? "The AI drafted this memo, so open the source numbers and check that they say the same. Approving it does not approve the loan."
              : "Check the text against its source documents, then approve it or send it back."}
          </Notice>
        ) : page.status === "in_review" ? (
          <Notice tone="amber">
            Waiting for {memo ? "someone in Commercial Lending or Risk" : "a colleague"} who can read the same sources to approve it. It cannot be edited until then.
          </Notice>
        ) : approvedNow !== undefined && page.version < approvedNow ? (
          <Notice tone="blue">
            This is an older version. <Link href={`/navigator/pages/${page.id}?version=${approvedNow}`}>Open the current one</Link>
          </Notice>
        ) : page.version < newest ? (
          <Notice tone="blue">
            This is the approved version. <Link href={`/navigator/pages/${page.id}?version=${newest}`}>A newer one</Link> is not approved yet.
          </Notice>
        ) : undefined
      }
      side={
        <>
          <Side title={page.status === "approved" ? "Approval" : "Author"}>
            <p className="break-words leading-5 text-slate-700">
              Written by {page.mine ? "you" : page.owner}.
              {page.status === "approved" && page.decided_at && ` Approved by ${page.decided_by} on ${when(page.decided_at)}.`}
            </p>
            {memo && (
              <p className="mt-1 leading-5 text-slate-700">
                First drafted by the AI from <ReviewLink id={memo.review_id}>a credit review</ReviewLink>.
              </p>
            )}
          </Side>
          {page.doc_ids.length > 0 ? (
            <Sources docIds={page.doc_ids} />
          ) : (
            <Side title="Who can read it">
              <p className="leading-5 text-slate-700">{page.team.join(", ")}. It has no source documents.</p>
            </Side>
          )}
        </>
      }
    >
      <div className="px-10 pb-10 pt-7 max-sm:px-5">
        <h1 className="mb-5 break-words font-display text-2xl font-semibold text-slate-900">{page.title}</h1>
        <ReadText body={page.body} />
      </div>

      {deciding && (
        <Modal
          title={deciding === "approve" ? `Approve version ${page.version}?` : "Send it back to the author?"}
          onClose={() => setDeciding(null)}
          footer={
            <>
              <button onClick={() => setDeciding(null)} className={BUTTON.plain}>
                Cancel
              </button>
              <button
                disabled={busy || (deciding === "return" && !note.trim())}
                onClick={async () => {
                  const body = { action: deciding, note, version: page.version, revision: page.revision };
                  setDeciding(null);
                  await act("decide", body, deciding === "approve" ? "Approved." : "Sent back to the author.");
                }}
                className={BUTTON.main}
              >
                {deciding === "approve" ? "Approve" : "Send back"}
              </button>
            </>
          }
        >
          <p>
            {deciding === "approve"
              ? "You are approving exactly the text you see here. Your name goes on the record, and any later change needs a new approval."
              : "It becomes a draft again, and the author sees your note."}
          </p>
          <label htmlFor="review-note" className="mb-1 mt-4 block font-medium text-slate-900">
            {deciding === "approve" ? "Note (optional)" : "What needs to change?"}
          </label>
          <textarea
            id="review-note"
            autoFocus
            rows={3}
            maxLength={1000}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          />
        </Modal>
      )}
    </Layout>
  );
}
