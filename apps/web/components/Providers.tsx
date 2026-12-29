"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useEffect, useState } from "react";

import { ToastProvider } from "@/components/Toast";
import { makeQueryClient } from "@/lib/queries";

export function Providers({ children }: { children: ReactNode }) {
  // One per tab, made here and not in a module, so the server never shares one between two people.
  const [client] = useState(makeQueryClient);

  // The browser's Back button can bring back a whole page, memory included, even after signing out.
  useEffect(() => {
    const onShow = (e: PageTransitionEvent) => {
      if (e.persisted) window.location.reload();
    };
    window.addEventListener("pageshow", onShow);
    return () => window.removeEventListener("pageshow", onShow);
  }, []);

  return (
    <QueryClientProvider client={client}>
      <ToastProvider>{children}</ToastProvider>
    </QueryClientProvider>
  );
}
