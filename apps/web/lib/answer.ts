import type { QueryClient } from "@tanstack/react-query";
import { create } from "zustand";

import { readAskEvents } from "@/lib/ask-stream";
import { queries } from "@/lib/queries";

// The answer being written lives here and not in the notebook screen, so it carries on while the reader is
// on another page and is still there when they come back. It belongs to one notebook, which may not be the
// one on screen.
export interface LiveAnswer {
  nbId: string;
  question: string;
  progress: string;
  text: string;
  error: string | null;
  savedId: string | null; // the saved message that replaces this one once the notebook has loaded it
}

interface Workspace {
  activeId: string | null; // the open notebook, so coming back returns to it
  live: LiveAnswer | null;
  sending: boolean;
  stopping: boolean;
  details: boolean | null; // the side panel: null until the reader opens or closes it
}

export const useWorkspace = create<Workspace>(() => ({ activeId: null, live: null, sending: false, stopping: false, details: null }));

let request: AbortController | null = null;

const update = (part: Partial<LiveAnswer>) =>
  useWorkspace.setState((s) => (s.live ? { live: { ...s.live, ...part } } : s));

const reload = (qc: QueryClient, nbId: string) => qc.fetchQuery({ ...queries.notebook(nbId), staleTime: 0 });

// After Stop, Navigator saves the text so far once the sentence in progress ends. Wait for that.
async function showStopped(qc: QueryClient, nbId: string) {
  for (let i = 0; i < 40; i++) {
    const last = (await reload(qc, nbId).catch(() => null))?.messages.at(-1);
    if (last?.role === "assistant") return update({ savedId: last.id });
    await new Promise((r) => setTimeout(r, 250));
  }
  update({ error: "Stopped before an answer was saved." });
}

const count = (n: number, thing: string) => `${n} ${thing}${n === 1 ? "" : "s"}`;

/** Ask a question and follow the answer to the end. True when an answer, or the reason for none, was saved.
 *  `everywhere` looks past the notebook's chosen documents, for this question only. */
export async function ask(qc: QueryClient, nbId: string, question: string, everywhere = false): Promise<boolean> {
  const ctrl = new AbortController();
  request = ctrl;
  useWorkspace.setState({
    sending: true,
    stopping: false,
    live: { nbId, question, progress: "Sending your question...", text: "", error: null, savedId: null },
  });
  try {
    const r = await fetch(`/api/notebooks/${encodeURIComponent(nbId)}/ask`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question, everywhere }),
      signal: ctrl.signal,
    });
    if (!r.ok || !r.body) {
      const data = await r.json().catch(() => ({}));
      const reasons = data?.detail?.reasons as string[] | undefined;
      update({ error: reasons?.join("; ") || `Request failed (${r.status})` });
      return false;
    }
    let text = "";
    let savedId: string | null = null;
    for await (const e of readAskEvents(r.body)) {
      if (e.type === "delta") update({ text: (text += e.text) });
      else if (e.type === "done") savedId = e.message.id;
      else if (e.step === "searching") update({ progress: "Searching your documents..." });
      else update({ progress: `Reading ${count(e.passages, "passage")} from ${count(e.documents, "document")}...` });
    }
    if (!savedId) {
      update({ error: "The connection dropped before the answer was finished." });
      return false;
    }
    update({ savedId });
    await reload(qc, nbId).catch(() => null);
    return true;
  } catch {
    if (ctrl.signal.aborted) await showStopped(qc, nbId);
    else update({ error: "Could not reach the Navigator service. Is the local stack running?" });
    return false;
  } finally {
    request = null;
    useWorkspace.setState({ sending: false, stopping: false });
    void qc.invalidateQueries({ queryKey: queries.notebooks().queryKey });
  }
}

export function stopAnswer() {
  useWorkspace.setState({ stopping: true });
  request?.abort();
}
