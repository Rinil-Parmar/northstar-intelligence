"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/navigator", label: "Workspace" },
  { href: "/navigator/pages", label: "Pages" },
  { href: "/navigator/credit-reviews", label: "Credit Review" },
  { href: "/navigator/agents", label: "Knowledge Agents" },
];

export function NavigatorTabs() {
  const path = usePathname() ?? "";
  return (
    <nav aria-label="Navigator sections" className="flex flex-shrink-0 items-center gap-1 overflow-x-auto overflow-y-hidden [scrollbar-width:none] border-b border-slate-200 bg-white px-3 sm:px-6">
      {TABS.map((t) => {
        const active = t.href === "/navigator" ? path === "/navigator" : path.startsWith(t.href);
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition-colors focus-visible:ring-2 focus-visible:ring-blue-500 ${
              active ? "border-indigo-600 text-slate-900" : "border-transparent text-slate-500 hover:text-slate-900"
            }`}
          >
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
