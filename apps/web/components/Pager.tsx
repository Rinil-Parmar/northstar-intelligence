"use client";

// One page size for every list, so paging feels the same across the platform.
export const PAGE_SIZE = 10;

// Every page when there are few; otherwise first, last and the current page's neighbours. null is a gap.
function pageWindow(page: number, pages: number): (number | null)[] {
  const out: (number | null)[] = [];
  for (let n = 1; n <= pages; n++) {
    if (pages <= 7 || n === 1 || n === pages || Math.abs(n - page) <= 1) out.push(n);
    else if (out[out.length - 1] !== null) out.push(null);
  }
  return out;
}

type PagerProps = {
  label: string; // names the list for screen readers
  page: number; // 1-based
  total: number;
  onPage: (page: number) => void;
};

export function Pager({ label, page, total, onPage }: PagerProps) {
  const pages = Math.ceil(total / PAGE_SIZE);
  if (pages <= 1) return null;
  const first = (page - 1) * PAGE_SIZE + 1;
  const last = Math.min(page * PAGE_SIZE, total);
  const btn =
    "min-w-7 rounded border px-2 py-1 font-medium tabular-nums focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40";
  const idle = "border-slate-200 bg-white text-slate-600 hover:bg-slate-50";

  return (
    <nav aria-label={`${label} pages`} className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
      <span className="tabular-nums" aria-live="polite">
        {first} to {last} of {total}
      </span>
      <div className="flex flex-wrap items-center gap-1">
        <button type="button" onClick={() => onPage(page - 1)} disabled={page <= 1} className={`${btn} ${idle}`}>
          Prev
        </button>
        {pageWindow(page, pages).map((n, i) =>
          n === null ? (
            <span key={`gap-${i}`} aria-hidden="true">
              ...
            </span>
          ) : (
            <button
              type="button"
              key={n}
              onClick={() => onPage(n)}
              aria-label={`Page ${n}`}
              aria-current={n === page ? "page" : undefined}
              className={`${btn} ${n === page ? "border-slate-800 bg-slate-800 text-white" : idle}`}
            >
              {n}
            </button>
          ),
        )}
        <button type="button" onClick={() => onPage(page + 1)} disabled={page >= pages} className={`${btn} ${idle}`}>
          Next
        </button>
      </div>
    </nav>
  );
}
