"use client";

import { type Role, useRole } from "@/lib/store";

const OPTIONS: { value: Role; label: string }[] = [
  { value: "Wealth", label: "Wealth Advisor" },
  { value: "Risk", label: "Risk Officer" },
  { value: "Compliance", label: "CISO Admin" },
];

export function RoleSelect() {
  const role = useRole((s) => s.role);
  const setRole = useRole((s) => s.setRole);
  return (
    <label className="flex items-center gap-2 text-xs text-slate-500">
      <span className="hidden sm:inline">Role</span>
      <select
        value={role}
        onChange={(e) => setRole(e.target.value as Role)}
        className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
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
