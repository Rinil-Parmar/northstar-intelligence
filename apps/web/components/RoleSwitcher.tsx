"use client";

import { type Role, useRole } from "@/lib/store";

const OPTIONS: { value: Role; label: string }[] = [
  { value: "Wealth", label: "Wealth Advisor" },
  { value: "Risk", label: "Risk Officer" },
  { value: "Compliance", label: "CISO Admin" },
];

export function RoleSwitcher() {
  const role = useRole((s) => s.role);
  const setRole = useRole((s) => s.setRole);
  return (
    <label className="flex items-center gap-2 text-[12px] text-muted">
      <span className="sr-only">Active entitlement role</span>
      <select
        value={role}
        onChange={(e) => setRole(e.target.value as Role)}
        className="rounded-md border bg-canvas px-2 py-1 text-[12px] text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt"
      >
        {OPTIONS.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}
