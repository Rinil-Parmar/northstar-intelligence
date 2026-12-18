"use client";

import { create } from "zustand";

export type Role = "Wealth" | "Risk" | "Compliance";

interface RoleState {
  role: Role;
  setRole: (role: Role) => void;
}

// Client-only UI state: which entitlement role the operator is acting as.
// Every data and inference call carries this to Harbour and Lighthouse.
export const useRole = create<RoleState>((set) => ({
  role: "Risk",
  setRole: (role) => set({ role }),
}));
