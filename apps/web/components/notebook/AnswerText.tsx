import type { ReactNode } from "react";

import type { Citation } from "@/lib/types";

const CITE = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
const INLINE = /(\*\*[^*\n]+\*\*|`[^`\n]+`|\[\d+(?:\s*,\s*\d+)*\])/g;
const BULLET = /^\s*[-*•]\s+/;
const STEP = /^\s*\d+[.)]\s+/;
// Navigator tells the model to start the line about anything missing with these words.
const NOT_FOUND = /^[\s\-*•]*not in your documents:\s*/i;

export const notFound = (limited: boolean) => (limited ? "Not in the documents you chose" : "Not in your documents");

const numbersIn = (part: string) => part.match(/\d+/g)?.map(Number) ?? [];

export interface Source extends Citation {
  label: number; // what the reader sees: 1 for the first source mentioned, 2 for the next
  number: number;
}

/** The passages an answer cites, in the order the reader meets them. */
export function sourcesOf(text: string, citations: Citation[]): Source[] {
  const mentioned = [...new Set([...text.matchAll(CITE)].flatMap((m) => numbersIn(m[0])))];
  // Answers saved before T-043 have no numbers on their citations, which are in number order.
  const sorted = [...mentioned].sort((a, b) => a - b);
  return citations
    .map((c, i) => ({ ...c, number: c.number ?? sorted[i] }))
    .sort((a, b) => mentioned.indexOf(a.number) - mentioned.indexOf(b.number))
    .map((c, i) => ({ ...c, label: i + 1 }));
}

function inline(text: string, sources: Source[], onOpen: (s: Source) => void): ReactNode[] {
  // The model writes "a fact [1]."; without that space the number sits against the word it belongs to.
  return text.replace(/ +(?=\[\d)/g, "").split(INLINE).map((part, i) => {
    if (part.startsWith("**") && part.length > 4) return <strong key={i} className="font-semibold text-slate-900">{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.length > 2) return <code key={i} className="rounded bg-slate-100 px-1 font-mono text-[13px]">{part.slice(1, -1)}</code>;
    if (!/^\[\d/.test(part)) return part;
    return numbersIn(part).map((n) => {
      const s = sources.find((x) => x.number === n);
      if (!s) return null;
      return (
        <button
          key={`${i}-${n}`}
          onClick={() => onOpen(s)}
          title={`${s.doc_id}, passage ${s.chunk_index + 1}`}
          aria-label={`Source ${s.label}: ${s.doc_id}, passage ${s.chunk_index + 1}`}
          className="ml-1 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded bg-blue-50 px-1 align-[1px] text-[11px] font-semibold tabular-nums text-blue-700 hover:bg-blue-600 hover:text-white focus-visible:ring-2 focus-visible:ring-blue-500"
        >
          {s.label}
        </button>
      );
    });
  });
}

/** An answer as text: paragraphs, lists, bold, and its sources as buttons. The model's output is never
 *  treated as HTML. While it is being written there are no sources yet, so their numbers are left out. */
export function AnswerText({
  text,
  sources,
  limited = false,
  onOpen,
}: {
  text: string;
  sources: Source[];
  limited?: boolean; // it could only read chosen documents, so the rest may still be in another one
  onOpen: (s: Source) => void;
}) {
  const blocks: { kind: "p" | "ul" | "ol" | "h" | "missing"; lines: string[] }[] = [];
  let open = false; // a blank line ends a paragraph, but not a list
  for (const line of text.split("\n")) {
    const last = blocks.at(-1);
    if (!line.trim()) {
      open = false;
      continue;
    }
    const kind = NOT_FOUND.test(line) ? "missing" : BULLET.test(line) ? "ul" : STEP.test(line) ? "ol" : /^#{1,6}\s/.test(line) ? "h" : "p";
    const body = line.replace(kind === "missing" ? NOT_FOUND : kind === "ul" ? BULLET : kind === "ol" ? STEP : /^#{1,6}\s+/, "");
    if (last && last.kind === kind && (kind === "ul" || kind === "ol" || (kind === "p" && open))) last.lines.push(body);
    else blocks.push({ kind, lines: [body] });
    open = true;
  }
  const show = (line: string) => inline(line, sources, onOpen);

  return (
    <div className="flex flex-col gap-3 break-words text-[15px] leading-7 text-slate-800">
      {blocks.map((b, i) => {
        if (b.kind === "ul" || b.kind === "ol") {
          const List = b.kind;
          return (
            <List key={i} className={`flex flex-col gap-1.5 pl-5 marker:text-slate-400 ${b.kind === "ul" ? "list-disc" : "list-decimal"}`}>
              {b.lines.map((l, j) => (
                <li key={j} className="pl-1">
                  {show(l)}
                </li>
              ))}
            </List>
          );
        }
        if (b.kind === "h") return <p key={i} className="font-semibold text-slate-900">{show(b.lines[0])}</p>;
        if (b.kind === "missing") {
          return (
            <p key={i} className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-[14px] leading-6 text-amber-900">
              <span className="font-semibold">{notFound(limited)}: </span>
              {show(b.lines[0])}
            </p>
          );
        }
        return <p key={i} className="whitespace-pre-wrap">{show(b.lines.join("\n"))}</p>;
      })}
    </div>
  );
}
