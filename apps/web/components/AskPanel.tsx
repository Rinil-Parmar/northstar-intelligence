"use client";

import { useState } from "react";

import { Badge, Button, Card, Mono } from "@/components/ui";
import { useRole } from "@/lib/store";
import type { AskResponse } from "@/lib/types";

export function AskPanel() {
  const role = useRole((s) => s.role);
  const [question, setQuestion] = useState(
    "What is the daily wire transfer limit for commercial clients?",
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AskResponse | null>(null);

  async function ask() {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const r = await fetch("/api/ask", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ question, roles: [role] }),
      });
      const data = await r.json();
      if (!r.ok) {
        const reasons = data?.detail?.reasons as string[] | undefined;
        setError(reasons?.join("; ") || data?.detail?.reason || `Request failed (${r.status})`);
      } else {
        setResult(data as AskResponse);
      }
    } catch {
      setError("Could not reach the Navigator service. Is the local stack running?");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <label htmlFor="question" className="block text-[12px] font-medium text-muted">
          Question (asked as {role})
        </label>
        <textarea
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          className="mt-2 w-full rounded-md border bg-canvas px-3 py-2 text-[14px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt"
        />
        <div className="mt-3 flex justify-end">
          <Button onClick={ask} disabled={loading || !question.trim()}>
            {loading ? "Asking..." : "Ask Navigator"}
          </Button>
        </div>
      </Card>

      {error && (
        <Card className="border-crimson/30 p-4">
          <p className="text-[13px] text-crimson-ink">{error}</p>
        </Card>
      )}

      {result && (
        <Card className="space-y-3 p-4">
          <div className="flex items-center gap-3">
            {result.grounded ? (
              <Badge tone="emerald">Grounded</Badge>
            ) : (
              <Badge tone="amber">No entitled sources</Badge>
            )}
            {result.model_id && (
              <span className="text-[12px] text-muted">
                model <Mono className="text-ink">{result.model_id}</Mono>
              </span>
            )}
          </div>
          <p className="text-[14px] leading-relaxed text-ink">{result.answer}</p>
          {result.citations.length > 0 && (
            <div>
              <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
                Citations
              </p>
              <ul className="flex flex-wrap gap-2">
                {result.citations.map((c, i) => (
                  <li
                    key={`${c.doc_id}-${c.chunk_index}`}
                    className="rounded border bg-panel px-2 py-1 text-[12px]"
                  >
                    <Mono>
                      [{i + 1}] {c.doc_id} #chunk{c.chunk_index}
                    </Mono>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="border-t pt-3 text-[12px] text-muted">
            trace <Mono className="text-ink">{result.trace_id}</Mono>
          </div>
        </Card>
      )}
    </div>
  );
}
