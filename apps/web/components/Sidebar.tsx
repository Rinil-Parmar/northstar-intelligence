"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import { flash } from "@/components/Toast";

const ACCENT = "#2563EB";
const MIN_W = 200;
const MAX_W = 380;
const DEFAULT_W = 240;
const RAIL_W = 72;
const PHONE_RAIL_W = 56;
const PHONE = "(max-width: 767px)";
const W_KEY = "ns_sidebar_w";
const COLLAPSED_KEY = "ns_sidebar_collapsed";

function Logo({ collapsed }: { collapsed: boolean }) {
  return (
    <div className={`flex items-center gap-3 ${collapsed ? "justify-center px-0 pb-7 pt-7" : "px-6 pb-9 pt-7"}`}>
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true" className="flex-shrink-0">
        <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill={ACCENT} />
      </svg>
      {!collapsed && (
        <div>
          <div className="font-display text-[15px] font-bold tracking-[0.5px] text-white">NORTHSTAR</div>
          <div className="mt-0.5 text-[10px] tracking-[1.8px] text-slate-500">INTELLIGENCE</div>
        </div>
      )}
    </div>
  );
}

function NavItem({
  href,
  label,
  active,
  collapsed,
  children,
}: {
  href: string;
  label: string;
  active: boolean;
  collapsed: boolean;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      title={collapsed ? label : undefined}
      className={`flex items-center rounded-md text-sm transition-colors ${
        collapsed ? "justify-center px-0 py-2.5" : "gap-3 px-3 py-2.5"
      } ${active ? "bg-white/[0.07] font-medium text-white" : "text-slate-400 hover:text-white"}`}
    >
      {children}
      {!collapsed && label}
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

  const [width, setWidth] = useState(DEFAULT_W);
  const [folded, setFolded] = useState(false); // the choice on a wide screen, which is remembered
  // On a phone the menu is a narrow strip, and opening it lays it over the page instead of squeezing the page.
  const [phone, setPhone] = useState(false);
  const [opened, setOpened] = useState(false);
  const collapsed = phone ? !opened : folded;
  const dragging = useRef(false);

  // Hydrate saved width/collapsed, and default to collapsed on a narrow viewport.
  useEffect(() => {
    const savedW = Number(localStorage.getItem(W_KEY));
    if (savedW >= MIN_W && savedW <= MAX_W) setWidth(savedW);
    const savedC = localStorage.getItem(COLLAPSED_KEY);
    if (savedC === null) setFolded(window.innerWidth < 1024);
    else setFolded(savedC === "1");
  }, []);

  useEffect(() => {
    localStorage.setItem(COLLAPSED_KEY, folded ? "1" : "0");
  }, [folded]);

  useEffect(() => {
    const query = window.matchMedia(PHONE);
    const check = () => setPhone(query.matches);
    check();
    query.addEventListener("change", check);
    return () => query.removeEventListener("change", check);
  }, []);

  useEffect(() => setOpened(false), [path]);

  useEffect(() => {
    if (!opened) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpened(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [opened]);

  useEffect(() => {
    if (width >= MIN_W && width <= MAX_W) localStorage.setItem(W_KEY, String(width));
  }, [width]);

  // Drag-to-resize.
  useEffect(() => {
    function onMove(e: MouseEvent) {
      if (!dragging.current) return;
      setWidth(Math.min(MAX_W, Math.max(MIN_W, e.clientX)));
    }
    function onUp() {
      if (!dragging.current) return;
      dragging.current = false;
      document.body.style.userSelect = "";
      document.body.style.cursor = "";
    }
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, []);

  const startDrag = useCallback(() => {
    dragging.current = true;
    document.body.style.userSelect = "none";
    document.body.style.cursor = "col-resize";
  }, []);

  async function signOut() {
    flash("info", "You have been signed out.");
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  const over = phone && opened;
  const effectiveWidth = collapsed ? (phone ? PHONE_RAIL_W : RAIL_W) : phone ? DEFAULT_W : width;

  return (
    <>
      {over && (
        <>
          <div aria-hidden="true" style={{ width: PHONE_RAIL_W }} className="flex-shrink-0" />
          <div aria-hidden="true" onClick={() => setOpened(false)} className="fixed inset-0 z-30 bg-slate-900/50" />
        </>
      )}
      {/* The server cannot tell a phone from a wide screen, so the style holds the strip narrow until this code runs. */}
      <nav
        aria-label="Main menu"
        style={{ width: effectiveWidth }}
        className={`${over ? "fixed left-0 z-40" : "sticky z-30 max-md:max-w-14 max-md:overflow-hidden"} top-0 flex h-screen flex-shrink-0 flex-col bg-sidebar text-sm`}
      >
        <div className={`relative flex items-center ${collapsed ? "flex-col" : ""}`}>
          <div className="flex-1">
            <Logo collapsed={collapsed} />
          </div>
          <button
            onClick={() => (phone ? setOpened((o) => !o) : setFolded((f) => !f))}
            aria-expanded={!collapsed}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={`flex h-6 w-6 items-center justify-center rounded-md border border-white/10 bg-sidebar text-slate-400 hover:bg-white/[0.08] hover:text-white ${
              collapsed ? "-mt-2 mb-2" : "absolute right-3 top-6"
            }`}
          >
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              {collapsed ? <path d="M5 3l4 4-4 4" /> : <path d="M9 3L5 7l4 4" />}
            </svg>
          </button>
        </div>

        <div className={`mt-2 flex flex-col gap-0.5 ${collapsed ? "px-2" : "px-3"}`}>
          <NavItem href="/" label="Dashboard" active={isDashboard} collapsed={collapsed}>
            {DashboardIcon}
          </NavItem>
          <NavItem href="/navigator" label="Navigator" active={path.startsWith("/navigator")} collapsed={collapsed}>
            {NavigatorIcon}
          </NavItem>
          <NavItem href="/harbour" label="Harbour" active={path.startsWith("/harbour")} collapsed={collapsed}>
            {HarbourIcon}
          </NavItem>
          <NavItem href="/lighthouse" label="Lighthouse" active={path.startsWith("/lighthouse")} collapsed={collapsed}>
            {LighthouseIcon}
          </NavItem>
          <NavItem href="/observability" label="Observability" active={path.startsWith("/observability")} collapsed={collapsed}>
            {ObservabilityIcon}
          </NavItem>
        </div>

        <div className="flex-grow" />

        <div className={`flex items-center border-t border-white/[0.06] py-4 ${collapsed ? "flex-col gap-2 px-2" : "gap-3 px-5"}`}>
          <div
            title={collapsed ? `${user.name} (${user.roles.join(", ") || "no roles"})` : undefined}
            className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-md text-xs font-semibold text-white"
            style={{ background: ACCENT }}
          >
            {initials(user.name) || "NS"}
          </div>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="truncate text-[13px] font-medium text-white">{user.name}</div>
              <div className="truncate text-[11px] text-slate-500" title={user.roles.join(", ")}>
                {user.roles.length > 3 ? `${user.roles.length} entitlements` : user.roles.join(" · ") || "No roles"}
              </div>
            </div>
          )}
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

        {/* Drag handle to resize (hidden when collapsed) */}
        {!collapsed && !phone && (
          <div
            onMouseDown={startDrag}
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize sidebar"
            title="Drag to resize"
            className="group absolute right-0 top-0 h-full w-1.5 cursor-col-resize"
          >
            <div className="h-full w-px bg-transparent transition-colors group-hover:bg-blue-500/60" />
          </div>
        )}
      </nav>
    </>
  );
}
