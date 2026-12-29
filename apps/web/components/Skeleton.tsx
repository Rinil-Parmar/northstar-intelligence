// Grey shapes in the place of what is loading, so the page does not jump when the data arrives.
export function Skeleton({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`block animate-pulse rounded bg-slate-200/70 motion-reduce:animate-none ${className}`} />;
}

export function SkeletonLines({ rows, className = "h-10", label }: { rows: number; className?: string; label: string }) {
  return (
    <div role="status" className="flex flex-col gap-2">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className={className} />
      ))}
    </div>
  );
}

// Shown the moment a link is clicked, before the page itself arrives.
export function PageSkeleton({ title, sub, split = false }: { title: string; sub: string; split?: boolean }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">{title}</h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">{sub}</span>
      </header>
      {split ? (
        <div className="flex flex-1 bg-white">
          <div className="w-70 flex-shrink-0 border-r border-slate-200 bg-[#FAFBFC] p-4">
            <SkeletonLines rows={6} className="h-12" label={`Loading ${title}`} />
          </div>
          <div className="flex-1" />
        </div>
      ) : (
        <div className="flex flex-col gap-5 p-6">
          <SkeletonLines rows={3} className="h-40" label={`Loading ${title}`} />
        </div>
      )}
    </div>
  );
}
