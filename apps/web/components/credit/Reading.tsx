"use client";

import { useEffect, useState } from "react";

const READ_STEPS = [
  { who: "The AI", does: "copies the figures and loan limits out of the documents." },
  { who: "The system", does: "checks every number against the text and works out the ratios." },
  { who: "You", does: "look at the result and confirm it." },
];

/** Shown while the documents are read. The service answers once, at the end, so there is no percentage to show. */
export function Reading({ docs, steps = READ_STEPS }: { docs: string[]; steps?: { who: string; does: string }[] }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="text-left text-[13px]">
      <div className="flex items-center gap-3">
        <span aria-hidden="true" className="h-5 w-5 flex-shrink-0 animate-spin rounded-full border-2 border-slate-200 border-t-blue-600 motion-reduce:animate-none" />
        <p role="status" className="font-semibold text-slate-900">
          Reading {docs.length === 1 ? "1 document" : `${docs.length} documents`}
        </p>
        <span aria-hidden="true" className="ml-auto tabular-nums text-slate-500">
          {seconds}s
        </span>
      </div>
      <ul className="mt-3 flex flex-col gap-1.5">
        {docs.map((d) => (
          <li key={d} className="animate-pulse truncate rounded-md bg-blue-50 px-3 py-2 text-blue-900 motion-reduce:animate-none">
            {d}
          </li>
        ))}
      </ul>
      <ol className="mt-5 flex flex-col gap-2 border-t border-slate-100 pt-4 leading-5 text-slate-600">
        {steps.map((s, i) => (
          <li key={s.who} className="flex gap-2">
            <span className="tabular-nums text-slate-500">{i + 1}.</span>
            <span>
              <b className="font-semibold text-slate-900">{s.who}</b> {s.does}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-4 text-slate-500">
        {seconds < 40 ? "This usually takes under half a minute." : "This is taking longer than usual. It is still working."}
      </p>
    </div>
  );
}

export function ReadFailed({ reason, what = "Nothing was read." }: { reason: string; what?: string }) {
  return (
    <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-left text-[13px] leading-5 text-red-800">
      <b className="font-semibold">{what}</b> {reason}
    </p>
  );
}
