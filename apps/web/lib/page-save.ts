import { useCallback, useEffect, useRef, useState } from "react";

// Saves a draft while it is being written. One save runs at a time and always sends the newest text. Each
// carries the revision it was made on, so an old tab cannot overwrite a newer one.

export interface Draft {
  title: string;
  body: Record<string, unknown>;
  doc_ids: string[];
  team: string[];
}

export type SaveState =
  | { is: "saved" }
  | { is: "saving" }
  | { is: "failed"; reason: string }
  | { is: "conflict"; reason: string };

const WAIT_MS = 800;
const GIVE_UP_MS = 20_000;

const running = new Map<string, Promise<unknown>>();

/** Resolves once a save of this page that is still on its way has finished. */
export async function saving(pageId: string): Promise<void> {
  await running.get(pageId);
}

export function usePageSave(pageId: string, startRevision: number, startPrivate: string[], startToWrite: string[] = []) {
  const [state, setState] = useState<SaveState>({ is: "saved" });
  const [privateData, setPrivateData] = useState(startPrivate);
  const [toWrite, setToWrite] = useState(startToWrite); // for a credit memo, what is still empty
  const revision = useRef(startRevision);
  const waiting = useRef<Draft | null>(null); // written but not saved yet
  const unsure = useRef<Draft | null>(null); // sent, but no answer came back: it may or may not be saved
  const stopped = useRef(false); // another tab saved a newer text, so this one must not save again
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  /** Save what is waiting, now. False when it could not be saved. */
  const flush = useCallback((): Promise<boolean> => {
    clearTimeout(timer.current);
    const work = async (): Promise<boolean> => {
      while (!stopped.current) {
        // Send an unsure one again first, exactly as it was. Navigator knows a repeat when it sees one.
        const draft = unsure.current ?? waiting.current;
        if (!draft) break;
        if (draft === waiting.current) waiting.current = null;
        setState({ is: "saving" });
        let reason = "Could not reach the server.";
        try {
          const r = await fetch(`/api/pages/${encodeURIComponent(pageId)}`, {
            method: "PUT",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ ...draft, revision: revision.current }),
            signal: AbortSignal.timeout(GIVE_UP_MS), // better to say so than to show "Saving..." for ever
          });
          const data = await r.json().catch(() => ({}));
          unsure.current = r.status >= 500 ? draft : null;
          if (r.ok) {
            revision.current = data.revision;
            setPrivateData(data.private);
            setToWrite(data.to_write);
            continue;
          }
          reason = data?.detail?.reasons?.[0] ?? "The server did not accept it.";
          stopped.current = r.status === 409;
        } catch {
          unsure.current = draft;
        }
        if (!unsure.current) waiting.current ??= draft;
        setState({ is: stopped.current ? "conflict" : "failed", reason });
        return false;
      }
      if (stopped.current) return false;
      setState({ is: "saved" });
      return true;
    };
    const mine = (running.get(pageId) ?? Promise.resolve()).then(work).finally(() => {
      if (running.get(pageId) === mine) running.delete(pageId);
    });
    running.set(pageId, mine);
    return mine;
  }, [pageId]);

  const change = useCallback(
    (draft: Draft) => {
      waiting.current = draft;
      if (stopped.current) return;
      setState({ is: "saving" });
      clearTimeout(timer.current);
      timer.current = setTimeout(() => void flush(), WAIT_MS);
    },
    [flush],
  );

  useEffect(() => {
    const onLeave = (e: BeforeUnloadEvent) => {
      if (!waiting.current && !unsure.current && !running.has(pageId)) return;
      void flush();
      e.preventDefault(); // the browser asks before it closes a page with unsaved text
    };
    window.addEventListener("beforeunload", onLeave);
    return () => {
      window.removeEventListener("beforeunload", onLeave);
      if (waiting.current || unsure.current) void flush();
    };
  }, [flush, pageId]);

  return { state, privateData, toWrite, change, flush, revision };
}
