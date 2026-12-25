"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

type ToastKind = "success" | "error" | "info";

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastApi {
  toast: (kind: ToastKind, message: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

// Safe to call anywhere: a no-op if there is no provider above (keeps components decoupled).
export function useToast(): ToastApi {
  return useContext(ToastContext) ?? { toast: () => {} };
}

// A one-shot message that survives a full page navigation (login -> dashboard, sign out -> login).
const FLASH_KEY = "ns_flash";
export function flash(kind: ToastKind, message: string) {
  try {
    sessionStorage.setItem(FLASH_KEY, JSON.stringify({ kind, message }));
  } catch {
    /* sessionStorage unavailable: skip the flash */
  }
}

const STYLES: Record<ToastKind, { ring: string; icon: React.ReactNode }> = {
  success: {
    ring: "border-l-emerald-500",
    icon: (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#059669" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 8.5l3 3 7-7" />
      </svg>
    ),
  },
  error: {
    ring: "border-l-red-500",
    icon: (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#dc2626" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M8 4v5M8 11.5v.5" />
        <circle cx="8" cy="8" r="6.5" />
      </svg>
    ),
  },
  info: {
    ring: "border-l-blue-500",
    icon: (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="#2563eb" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M8 7.5v4M8 4.5v.5" />
        <circle cx="8" cy="8" r="6.5" />
      </svg>
    ),
  },
};

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const idRef = useRef(0);
  const timers = useRef<Record<number, ReturnType<typeof setTimeout>>>({});

  const remove = useCallback((id: number) => {
    setItems((list) => list.filter((t) => t.id !== id));
    const handle = timers.current[id];
    if (handle) {
      clearTimeout(handle);
      delete timers.current[id];
    }
  }, []);

  const toast = useCallback(
    (kind: ToastKind, message: string) => {
      const id = ++idRef.current;
      setItems((list) => [...list.slice(-3), { id, kind, message }]);
      timers.current[id] = setTimeout(() => remove(id), 4200);
    },
    [remove],
  );

  // Show any flash left by the previous page (survives navigation).
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(FLASH_KEY);
      if (raw) {
        sessionStorage.removeItem(FLASH_KEY);
        const f = JSON.parse(raw) as { kind: ToastKind; message: string };
        if (f?.message) toast(f.kind ?? "info", f.message);
      }
    } catch {
      /* ignore */
    }
  }, [toast]);

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div
        className="pointer-events-none fixed bottom-4 right-4 z-[200] flex w-[min(92vw,360px)] flex-col gap-2"
        aria-live="polite"
        aria-atomic="false"
      >
        {items.map((t) => (
          <div
            key={t.id}
            role={t.kind === "error" ? "alert" : "status"}
            className={`ns-toast pointer-events-auto flex items-start gap-2.5 rounded-lg border border-slate-200 border-l-4 bg-white px-3.5 py-3 shadow-lg ${STYLES[t.kind].ring}`}
          >
            <span className="mt-0.5 flex-shrink-0">{STYLES[t.kind].icon}</span>
            <span className="min-w-0 flex-1 text-[13px] leading-snug text-slate-700">{t.message}</span>
            <button
              onClick={() => remove(t.id)}
              aria-label="Dismiss"
              className="-mr-1 flex-shrink-0 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            >
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
                <path d="M3.5 3.5l7 7M10.5 3.5l-7 7" />
              </svg>
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
