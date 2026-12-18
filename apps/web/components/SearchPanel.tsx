"use client";

import { useState } from "react";

import { Button, Card } from "@/components/ui";
import { useRole } from "@/lib/store";
import type { SearchResponse } from "@/lib/types";

export function SearchPanel() {
  const role = useRole((s) => s.role);
  const [query, setQuery] = useState("wire transfer limit");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SearchResponse | null>(null);

  async function search() {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const r = await fetch("/api/search", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ query, roles: [role], top_k: 5 }),
      });
      const data = await r.json();
      if (!r.ok) setError(`Request failed (${r.status})`);
      else setResult(data as SearchResponse);
    } catch {
      setError("Could not reach the Harbour service. Is the local stack running?");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <label htmlFor="query" className="block text-sm font-medium text-muted">
          Search the trusted index (as {role})
        </label>
        <div className="mt-2 flex gap-2">
          <input
            id="query"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          />
          <Button onClick={search} disabled={loading || !query.trim()}>
            {loading ? "Searching..." : "Search"}
          </Button>
        </div>
      </Card>

      {error && (
        <Card className="border-danger/40">
          <p className="text-sm text-danger">{error}</p>
        </Card>
      )}

      {result && result.hits.length === 0 && (
        <Card>
          <p className="text-sm text-muted">
            No chunks you are entitled to see match that query. Try a different query or role.
          </p>
        </Card>
      )}

      {result && result.hits.length > 0 && (
        <ul className="space-y-3">
          {result.hits.map((h) => (
            <li key={`${h.doc_id}-${h.chunk_index}`}>
              <Card>
                <div className="mb-1 flex items-center justify-between text-xs text-muted">
                  <span className="font-mono">
                    {h.doc_id} #chunk{h.chunk_index}
                  </span>
                  <span>score {h.score.toFixed(4)}</span>
                </div>
                <p className="text-sm leading-relaxed">{h.content}</p>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
