"use client";

import { useState } from "react";

import { Button, Card } from "@/components/ui";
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
      <Card>
        <label htmlFor="question" className="block text-sm font-medium text-muted">
          Question (asked as {role})
        </label>
        <textarea
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          className="mt-2 w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        />
        <div className="mt-3 flex justify-end">
          <Button onClick={ask} disabled={loading || !question.trim()}>
            {loading ? "Asking..." : "Ask"}
          </Button>
        </div>
      </Card>

      {error && (
        <Card className="border-danger/40">
          <p className="text-sm text-danger">{error}</p>
        </Card>
      )}

      {result && (
        <Card className="space-y-4">
          <div className="flex items-center gap-2">
            <span
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                result.grounded ? "bg-success/15 text-success" : "bg-warning/15 text-warning"
              }`}
            >
              {result.grounded ? "Grounded" : "No entitled sources"}
            </span>
            {result.model_id && <span className="text-xs text-muted">model: {result.model_id}</span>}
          </div>
          <p className="text-sm leading-relaxed">{result.answer}</p>
          {result.citations.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">Citations</p>
              <ul className="flex flex-wrap gap-2">
                {result.citations.map((c, i) => (
                  <li
                    key={`${c.doc_id}-${c.chunk_index}`}
                    className="rounded-md border bg-background px-2 py-1 text-xs"
                  >
                    [{i + 1}] {c.doc_id} #chunk{c.chunk_index}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="font-mono text-xs text-muted">trace_id: {result.trace_id}</p>
        </Card>
      )}
    </div>
  );
}
