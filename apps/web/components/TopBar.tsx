"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { RoleSelector } from "@/components/RoleSelector";
import { StatusPill } from "@/components/StatusPill";

const PILLARS = [
  { href: "/navigator", label: "Navigator" },
  { href: "/harbour", label: "Harbour" },
  { href: "/lighthouse", label: "Lighthouse" },
];

export function TopBar() {
  const path = usePathname();
  return (
    <header className="bg-brand text-white">
      <div className="mx-auto flex max-w-5xl items-center gap-6 px-6 py-3">
        <Link href="/navigator" className="flex items-center gap-2 font-semibold tracking-tight">
          <span aria-hidden className="inline-block h-2.5 w-2.5 rounded-full bg-accent" />
          NorthStar
        </Link>
        <nav aria-label="Pillars" className="flex items-center gap-1">
          {PILLARS.map((p) => {
            const active = path?.startsWith(p.href) ?? false;
            return (
              <Link
                key={p.href}
                href={p.href}
                aria-current={active ? "page" : undefined}
                className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
                  active
                    ? "bg-white/15 font-medium text-white"
                    : "text-white/70 hover:bg-white/10 hover:text-white"
                }`}
              >
                {p.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-4">
          <StatusPill />
          <RoleSelector />
        </div>
      </div>
    </header>
  );
}
