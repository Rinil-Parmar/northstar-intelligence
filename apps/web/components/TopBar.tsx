"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { RoleSwitcher } from "@/components/RoleSwitcher";
import { StatusPill } from "@/components/StatusPill";

const PILLARS = [
  { href: "/navigator", label: "Navigator" },
  { href: "/harbour", label: "Harbour" },
  { href: "/lighthouse", label: "Lighthouse" },
];

export function TopBar() {
  const path = usePathname();
  return (
    <header className="h-[52px] border-b bg-canvas">
      <div className="mx-auto flex h-[52px] max-w-6xl items-center gap-6 px-6">
        <Link href="/navigator" className="flex items-center gap-2" aria-label="NorthStar Intelligence home">
          <span aria-hidden className="h-4 w-1 rounded-sm bg-crimson" />
          <span className="font-display text-sm font-semibold tracking-tight text-ink">
            NorthStar <span className="font-normal text-muted">Intelligence</span>
          </span>
        </Link>

        <nav aria-label="Pillars" className="flex items-center gap-0.5 rounded-md border bg-panel p-0.5">
          {PILLARS.map((p) => {
            const active = path?.startsWith(p.href) ?? false;
            return (
              <Link
                key={p.href}
                href={p.href}
                aria-current={active ? "page" : undefined}
                className={`rounded px-3 py-1 text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-canvas text-crimson-ink shadow-sm"
                    : "text-muted hover:text-ink"
                }`}
              >
                {p.label}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          <StatusPill />
          <RoleSwitcher />
        </div>
      </div>
    </header>
  );
}
