"use client";

import { useEffect, useState } from "react";

type Status = "online" | "degraded" | "offline";

const MAP: Record<Status, { dot: string; label: string }> = {
  online: { dot: "bg-success", label: "Online" },
  degraded: { dot: "bg-warning", label: "Degraded" },
  offline: { dot: "bg-danger", label: "Offline" },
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
          setStatus(d.status === "ok" ? "online" : d.status === "offline" ? "offline" : "degraded");
        }
      } catch {
        if (alive) setStatus("offline");
      }
    }
    poll();
    const id = setInterval(poll, 10000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const m = MAP[status];
  return (
    <span
      className="flex items-center gap-2 rounded-full border border-white/20 px-3 py-1 text-xs text-white/90"
      aria-live="polite"
    >
      <span aria-hidden className={`h-2 w-2 rounded-full ${m.dot}`} />
      Control plane: {m.label}
    </span>
  );
}
