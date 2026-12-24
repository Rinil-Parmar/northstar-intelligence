"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

const ACCENT = "#2563EB";

function Logo() {
  return (
    <div className="flex items-center gap-3 px-6 pb-9 pt-7">
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill={ACCENT} />
      </svg>
      <div>
        <div className="font-display text-[15px] font-bold tracking-[0.5px] text-white">NORTHSTAR</div>
        <div className="mt-0.5 text-[10px] tracking-[1.8px] text-slate-500">INTELLIGENCE</div>
      </div>
    </div>
  );
}

function NavItem({
  href,
  label,
  active,
  children,
}: {
  href: string;
  label: string;
  active: boolean;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 rounded-md px-3 py-2.5 text-sm transition-colors ${
        active ? "bg-white/[0.07] font-medium text-white" : "text-slate-400 hover:text-white"
      }`}
    >
      {children}
      {label}
    </Link>
  );
}

const DashboardIcon = (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="2" y="2" width="6" height="6" rx="1" />
    <rect x="10" y="2" width="6" height="6" rx="1" />
    <rect x="2" y="10" width="6" height="6" rx="1" />
    <rect x="10" y="10" width="6" height="6" rx="1" />
  </svg>
);
const NavigatorIcon = (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 4h12a1 1 0 011 1v7a1 1 0 01-1 1H6.5L3 16V5a1 1 0 011-1z" />
    <path d="M7 8h4" />
    <path d="M7 11h2" />
  </svg>
);
const HarbourIcon = (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <ellipse cx="9" cy="4.5" rx="6" ry="2.5" />
    <path d="M3 4.5v9c0 1.38 2.69 2.5 6 2.5s6-1.12 6-2.5v-9" />
    <path d="M3 9c0 1.38 2.69 2.5 6 2.5s6-1.12 6-2.5" />
  </svg>
);
const LighthouseIcon = (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M9 2l6 2.5v4.5c0 3.87-2.63 6.56-6 7.88C5.63 15.56 3 12.87 3 9V4.5L9 2z" />
    <path d="M9 7v3" />
    <circle cx="9" cy="12.5" r="0.5" fill="currentColor" />
  </svg>
);
const ObservabilityIcon = (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M1 9h3l2-5 3 10 2-5h5" />
  </svg>
);
const SettingsIcon = (
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="9" cy="9" r="2.5" />
    <path d="M9 1v2m0 12v2M3.34 3.34l1.42 1.42m8.48 8.48l1.42 1.42M1 9h2m12 0h2M3.34 14.66l1.42-1.42m8.48-8.48l1.42-1.42" />
  </svg>
);

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");
}

export function Sidebar({ user }: { user: { name: string; email: string; roles: string[] } }) {
  const path = usePathname() ?? "/";
  const isDashboard = path === "/";

  async function signOut() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }
  return (
    <nav className="sticky top-0 flex h-screen w-60 flex-shrink-0 flex-col bg-sidebar text-sm">
      <Logo />
      <div className="flex flex-col gap-0.5 px-3">
        <NavItem href="/" label="Dashboard" active={isDashboard}>
          {DashboardIcon}
        </NavItem>
        <NavItem href="/navigator" label="Navigator" active={path.startsWith("/navigator")}>
          {NavigatorIcon}
        </NavItem>
        <NavItem href="/harbour" label="Harbour" active={path.startsWith("/harbour")}>
          {HarbourIcon}
        </NavItem>
        <NavItem href="/lighthouse" label="Lighthouse" active={path.startsWith("/lighthouse")}>
          {LighthouseIcon}
        </NavItem>
        <NavItem href="/observability" label="Observability" active={path.startsWith("/observability")}>
          {ObservabilityIcon}
        </NavItem>
      </div>

      <div className="flex-grow" />

      <div className="mb-3 px-3">
        <span className="flex items-center gap-3 rounded-md px-3 py-2.5 text-sm text-slate-400">
          {SettingsIcon}
          Settings
        </span>
      </div>
      <div className="flex items-center gap-3 border-t border-white/[0.06] px-5 py-4">
        <div
          className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-md text-xs font-semibold text-white"
          style={{ background: ACCENT }}
        >
          {initials(user.name) || "NS"}
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium text-white">{user.name}</div>
          <div className="truncate text-[11px] text-slate-500">{user.roles.join(" · ") || "No roles"}</div>
        </div>
        <button
          onClick={signOut}
          title="Sign out"
          aria-label="Sign out"
          className="flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md text-slate-400 hover:bg-white/[0.07] hover:text-white"
        >
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M6 14H3a1 1 0 01-1-1V3a1 1 0 011-1h3" />
            <path d="M10.5 11L14 8l-3.5-3M14 8H6" />
          </svg>
        </button>
      </div>
    </nav>
  );
}
