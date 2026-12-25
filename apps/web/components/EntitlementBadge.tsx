// Read-only display of the signed-in user's entitlements. The role is fixed by the account, not a
// client toggle, so this is a label, not a control. RBAC is enforced on the server.
export function EntitlementBadge({ roles }: { roles: string[] }) {
  return (
    <span
      title="Your entitlements come from your signed-in account and are enforced on the server."
      className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-600"
    >
      Entitlements: <span className="text-slate-900">{roles.join(", ") || "no entitlements"}</span>
    </span>
  );
}
