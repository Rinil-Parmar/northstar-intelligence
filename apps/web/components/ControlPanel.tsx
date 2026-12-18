"use client";

import { useEffect, useState } from "react";

import { Button, Card } from "@/components/ui";
import type { ModelInfo } from "@/lib/types";

const TIER_STYLE: Record<number, string> = {
  1: "bg-danger/15 text-danger",
  2: "bg-warning/15 text-warning",
  3: "bg-success/15 text-success",
};

export function ControlPanel() {
  const [models, setModels] = useState<ModelInfo[] | null>(null);
  const [registryError, setRegistryError] = useState<string | null>(null);

  const [agentId, setAgentId] = useState("navigator-default");
  const [tripped, setTripped] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const r = await fetch("/api/registry", { cache: "no-store" });
        const d = await r.json();
        if (alive) setModels(d.models ?? []);
      } catch {
        if (alive) setRegistryError("Could not reach the Lighthouse service.");
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  async function act(action: "trip" | "reset") {
    setBusy(true);
    setSwitchError(null);
    try {
      const r = await fetch("/api/killswitch", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ agent_id: agentId, action, reason: "operator action from console" }),
      });
      const d = await r.json();
      if (!r.ok) setSwitchError(`Request failed (${r.status})`);
      else setTripped(d.tripped);
    } catch {
      setSwitchError("Could not reach the Lighthouse service.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">
          OSFI E-23 model registry
        </h2>
        {registryError && <Card className="border-danger/40"><p className="text-sm text-danger">{registryError}</p></Card>}
        {!registryError && !models && <Card><p className="text-sm text-muted">Loading registry...</p></Card>}
        {models && models.length === 0 && <Card><p className="text-sm text-muted">No models registered.</p></Card>}
        {models && models.length > 0 && (
          <Card className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-b text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-4 py-3">Model</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Risk tier</th>
                  <th className="px-4 py-3">Purpose</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.model_id} className="border-b last:border-0">
                    <td className="px-4 py-3 font-mono text-xs">{m.model_id}</td>
                    <td className="px-4 py-3 text-muted">{m.owner}</td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TIER_STYLE[m.risk_tier] ?? "bg-muted/15 text-muted"}`}>
                        Tier {m.risk_tier}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted">{m.purpose}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Agent kill switch</h2>
        <Card className="space-y-3">
          <label htmlFor="agent" className="block text-sm font-medium text-muted">
            Agent id
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <input
              id="agent"
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
            <Button variant="ghost" onClick={() => act("trip")} disabled={busy || !agentId.trim()}>
              Trip
            </Button>
            <Button variant="ghost" onClick={() => act("reset")} disabled={busy || !agentId.trim()}>
              Reset
            </Button>
            {tripped !== null && (
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ${tripped ? "bg-danger/15 text-danger" : "bg-success/15 text-success"}`}
              >
                {tripped ? "Tripped (inference halted)" : "Clear"}
              </span>
            )}
          </div>
          {switchError && <p className="text-sm text-danger">{switchError}</p>}
        </Card>
      </section>
    </div>
  );
}
