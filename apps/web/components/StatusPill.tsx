"use client";

import { useEffect, useState } from "react";

type Status = "active" | "degraded" | "offline";

const MAP: Record<Status, { dot: string; label: string; text: string }> = {
  active: { dot: "bg-emerald", label: "Active", text: "text-ink" },
  degraded: { dot: "bg-amber", label: "Degraded", text: "text-ink" },
  offline: { dot: "bg-crimson", label: "Offline", text: "text-crimson-ink" },
};

export function StatusPill() {
  const [status, setStatus] = useState<Status>("degraded");

  useEffect(() => {
    let alive = true;
    async function poll() {
      try {
        const r = await fetch("/api/health", { cache: "no-store" });
        const d = await r.json();
        if (alive) {
          setStatus(d.status === "ok" ? "active" : d.status === "offline" ? "offline" : "degraded");
        }
      } catch {
        if (alive) setStatus("offline");
      }
    }
    poll();
    const id = setInterval(poll, 8000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const m = MAP[status];
  return (
    <span
      className={`flex items-center gap-2 rounded-full border px-2.5 py-1 text-[12px] ${m.text}`}
      aria-live="polite"
    >
      <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />
      Control Plane: {m.label}
    </span>
  );
}
