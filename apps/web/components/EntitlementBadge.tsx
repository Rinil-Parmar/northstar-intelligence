// Read-only display of the signed-in user's entitlements. The role is fixed by the account, not a
// client toggle, so this is a label, not a control. RBAC is enforced on the server.
export function EntitlementBadge({ roles }: { roles: string[] }) {
  const label = roles.length === 0 ? "no entitlements" : roles.length > 4 ? `${roles.length} entitlements` : roles.join(", ");
  return (
    <span
      title={roles.length > 0 ? `${roles.join(", ")} — enforced on the server` : "No entitlements"}
      className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-600"
    >
      Entitlements: <span className="text-slate-900">{label}</span>
    </span>
  );
}
