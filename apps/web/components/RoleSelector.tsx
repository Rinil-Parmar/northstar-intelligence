"use client";

import { type Role, useRole } from "@/lib/store";

const ROLES: Role[] = ["Wealth", "Risk", "Compliance"];

export function RoleSelector() {
  const role = useRole((s) => s.role);
  const setRole = useRole((s) => s.setRole);
  return (
    <label className="flex items-center gap-2 text-sm text-white/80">
      <span aria-hidden>Role</span>
      <span className="sr-only">Active entitlement role</span>
      <select
        value={role}
        onChange={(e) => setRole(e.target.value as Role)}
        className="rounded-md border border-white/20 bg-brand px-2 py-1 text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        {ROLES.map((r) => (
          <option key={r} value={r} className="text-foreground">
            {r}
          </option>
        ))}
      </select>
    </label>
  );
}
