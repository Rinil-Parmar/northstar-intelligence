import type { NotebookMessage } from "@/lib/types";

// What Navigator streams while it answers: how far it is, checked text, then the message exactly as it was saved.
export type AskEvent =
  | { type: "step"; step: "searching" }
  | { type: "step"; step: "reading"; passages: number; documents: number }
  | { type: "delta"; text: string }
  | { type: "done"; message: NotebookMessage };

// Reads server-sent events from a fetch body. EventSource is no use here because it cannot POST.
export async function* readAskEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<AskEvent> {
  const reader = body.pipeThrough(new TextDecoderStream() as TransformStream<Uint8Array, string>).getReader();
  let held = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    held += value;
    const events = held.split("\n\n");
    held = events.pop() ?? "";
    for (const e of events) {
      if (e.startsWith("data: ")) yield JSON.parse(e.slice(6)) as AskEvent;
    }
  }
}
