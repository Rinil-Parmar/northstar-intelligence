"use client";

import { useEffect, useState } from "react";

import { Badge, Button, Card, Mono } from "@/components/ui";
import type { ModelInfo } from "@/lib/types";

const TIER_TONE: Record<number, "crimson" | "amber" | "emerald"> = {
  1: "crimson",
  2: "amber",
  3: "emerald",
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
        <h2 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-muted">
          OSFI E-23 model registry
        </h2>
        {registryError && (
          <Card className="border-crimson/30 p-4">
            <p className="text-[13px] text-crimson-ink">{registryError}</p>
          </Card>
        )}
        {!registryError && !models && (
          <Card className="p-4">
            <p className="text-[13px] text-muted">Loading registry...</p>
          </Card>
        )}
        {models && models.length === 0 && (
          <Card className="p-4">
            <p className="text-[13px] text-muted">No models registered.</p>
          </Card>
        )}
        {models && models.length > 0 && (
          <Card className="overflow-hidden">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-panel text-[11px] uppercase tracking-wide text-muted">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Model</th>
                  <th className="px-4 py-2.5 font-medium">Owner</th>
                  <th className="px-4 py-2.5 font-medium">Risk tier</th>
                  <th className="px-4 py-2.5 font-medium">Purpose</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {models.map((m) => (
                  <tr key={m.model_id}>
                    <td className="px-4 py-2.5">
                      <Mono className="text-ink">{m.model_id}</Mono>
                    </td>
                    <td className="px-4 py-2.5 text-muted">{m.owner}</td>
                    <td className="px-4 py-2.5">
                      <Badge tone={TIER_TONE[m.risk_tier] ?? "neutral"}>Tier {m.risk_tier}</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted">{m.purpose}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </section>

      <section>
        <h2 className="mb-2 text-[12px] font-semibold uppercase tracking-wide text-muted">
          Agent kill switch
        </h2>
        <Card className="space-y-3 p-4">
          <label htmlFor="agent" className="block text-[12px] font-medium text-muted">
            Agent id
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <input
              id="agent"
              value={agentId}
              onChange={(e) => setAgentId(e.target.value)}
              className="rounded-md border bg-canvas px-3 py-1.5 font-mono text-[13px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt"
            />
            <Button variant="crimson" onClick={() => act("trip")} disabled={busy || !agentId.trim()}>
              Trip kill switch
            </Button>
            <Button variant="ghost" onClick={() => act("reset")} disabled={busy || !agentId.trim()}>
              Reset
            </Button>
            {tripped !== null &&
              (tripped ? (
                <Badge tone="crimson">Tripped: inference halted</Badge>
              ) : (
                <Badge tone="emerald">Clear</Badge>
              ))}
          </div>
          {switchError && <p className="text-[13px] text-crimson-ink">{switchError}</p>}
        </Card>
      </section>
    </div>
  );
}
