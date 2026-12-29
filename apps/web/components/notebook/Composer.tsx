"use client";

import { useEffect, useRef } from "react";

import { scopeLabel } from "@/components/notebook/DocumentPicker";

/** Where a question is typed, with the documents it will be answered from always in view. */
export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  onChoose,
  docIds,
  sending,
  answering,
  stopping,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  onStop: () => void;
  onChoose: () => void;
  docIds: string[] | null;
  sending: boolean; // an answer is being written, here or in another notebook
  answering: boolean; // it is being written here
  stopping: boolean;
}) {
  const box = useRef<HTMLTextAreaElement | null>(null);
  // Grow with the text, up to about seven lines.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 190)}px`;
  }, [value]);

  return (
    <div className="px-6 pb-4">
      <div className="mx-auto max-w-3xl rounded-2xl border border-slate-300 bg-white shadow-sm focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-100">
        <label htmlFor="msg-input" className="sr-only">
          Your question
        </label>
        <textarea
          id="msg-input"
          ref={box}
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            // isComposing: Enter is choosing a word in an input method, not sending.
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              onSend();
            }
          }}
          placeholder="Ask a question about your documents"
          className="block w-full resize-none bg-transparent px-4 pb-1 pt-3.5 text-[15px] leading-6 text-slate-900 outline-none placeholder:text-slate-500"
        />
        <div className="flex items-center gap-3 px-2.5 pb-2.5">
          <button
            onClick={onChoose}
            title="Choose which documents to answer from"
            aria-label={`Answering from: ${scopeLabel(docIds)}. Change`}
            className={`flex min-w-0 max-w-[60%] items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-medium focus-visible:ring-2 focus-visible:ring-blue-500 ${
              docIds ? "bg-blue-50 text-blue-800 hover:bg-blue-100" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="flex-shrink-0" aria-hidden="true">
              <path d="M9.5 1.5H4a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1V5zM9.5 1.5V5H13M5.5 8.5h5M5.5 11h3" />
            </svg>
            <span className="truncate">{scopeLabel(docIds)}</span>
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" className="flex-shrink-0" aria-hidden="true">
              <path d="M2.5 4L5 6.5 7.5 4" />
            </svg>
          </button>
          <span className="ml-auto hidden whitespace-nowrap text-[12px] text-slate-500 lg:block">Shift + Enter for a new line</span>
          {answering ? (
            <button
              onClick={onStop}
              disabled={stopping}
              aria-label="Stop answering"
              title="Stop answering"
              className="ml-auto flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-slate-900 hover:bg-slate-700 focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:opacity-40 lg:ml-0"
            >
              <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
                <rect width="12" height="12" rx="2" fill="#FFFFFF" />
              </svg>
            </button>
          ) : (
            <button
              onClick={onSend}
              disabled={sending || !value.trim()}
              aria-label="Send question"
              title={sending ? "Another notebook is still answering" : "Send"}
              className="ml-auto flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-blue-600 hover:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 disabled:bg-slate-300 lg:ml-0"
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#FFFFFF" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M8 13V3M3.5 7.5L8 3l4.5 4.5" />
              </svg>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
