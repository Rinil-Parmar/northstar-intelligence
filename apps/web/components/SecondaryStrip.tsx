"use client";

import { usePathname } from "next/navigation";

type Module = { label: string; live: boolean };

const MODULES: Record<string, Module[]> = {
  "/navigator": [
    { label: "Notebooks", live: true },
    { label: "Create", live: false },
    { label: "Pages", live: false },
    { label: "Agents", live: false },
  ],
  "/harbour": [
    { label: "Hybrid Index & Lineage", live: true },
    { label: "Ingestion", live: false },
    { label: "PII & RBAC", live: false },
  ],
  "/lighthouse": [
    { label: "Guardrails & Kill Switch", live: true },
    { label: "E-23 Registry", live: true },
    { label: "Token Router", live: false },
    { label: "Traces", live: false },
  ],
};

export function SecondaryStrip() {
  const path = usePathname();
  const key = Object.keys(MODULES).find((k) => path?.startsWith(k)) ?? "/navigator";
  const modules = MODULES[key];

  return (
    <div className="h-10 border-b bg-panel">
      <nav aria-label="Modules" className="mx-auto flex h-10 max-w-6xl items-center gap-1 px-6">
        {modules.map((m, i) => (
          <span
            key={m.label}
            aria-current={m.live && i === 0 ? "page" : undefined}
            className={`relative px-3 py-1 text-[13px] ${
              m.live ? "font-medium text-ink" : "text-muted/70"
            }`}
          >
            {m.label}
            {!m.live && (
              <span className="ml-1 text-[10px] uppercase tracking-wide text-muted/60">soon</span>
            )}
            {m.live && i === 0 && (
              <span aria-hidden className="absolute inset-x-2 -bottom-[1px] h-0.5 bg-crimson" />
            )}
          </span>
        ))}
      </nav>
    </div>
  );
}
