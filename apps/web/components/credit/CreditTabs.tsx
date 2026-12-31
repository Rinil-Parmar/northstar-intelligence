"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/navigator/credit-reviews", label: "Reviews" },
  { href: "/navigator/credit-reviews/portfolio", label: "Portfolio" },
];

export function CreditTabs() {
  const path = usePathname();
  return (
    <nav aria-label="Credit Review sections" className="flex rounded-lg border border-slate-200 bg-white p-0.5">
      {TABS.map((t) => (
        <Link
          key={t.href}
          href={t.href}
          aria-current={path === t.href ? "page" : undefined}
          style={{ color: path === t.href ? "white" : undefined }}
          className={`rounded-md px-3 py-1.5 text-[13px] font-medium focus-visible:ring-2 focus-visible:ring-blue-500 ${
            path === t.href ? "bg-slate-900" : "text-slate-600 hover:text-slate-900"
          }`}
        >
          {t.label}
        </Link>
      ))}
    </nav>
  );
}
