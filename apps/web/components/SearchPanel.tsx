"use client";

import { useState } from "react";

import { Button, Card, Mono } from "@/components/ui";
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
      <Card className="p-4">
        <label htmlFor="query" className="block text-[12px] font-medium text-muted">
          Hybrid search (as {role})
        </label>
        <div className="mt-2 flex gap-2">
          <input
            id="query"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-md border bg-canvas px-3 py-2 text-[14px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt"
          />
          <Button onClick={search} disabled={loading || !query.trim()}>
            {loading ? "Searching..." : "Search"}
          </Button>
        </div>
      </Card>

      {error && (
        <Card className="border-crimson/30 p-4">
          <p className="text-[13px] text-crimson-ink">{error}</p>
        </Card>
      )}

      {result && result.hits.length === 0 && (
        <Card className="p-4">
          <p className="text-[13px] text-muted">
            No chunks you are entitled to see match that query. Try a different query or role.
          </p>
        </Card>
      )}

      {result && result.hits.length > 0 && (
        <Card className="divide-y overflow-hidden">
          {result.hits.map((h) => (
            <div key={`${h.doc_id}-${h.chunk_index}`} className="p-4">
              <div className="mb-1 flex items-center justify-between text-[12px] text-muted">
                <Mono className="text-cobalt">
                  {h.doc_id} #chunk{h.chunk_index}
                </Mono>
                <span>
                  score <Mono className="text-ink">{h.score.toFixed(4)}</Mono>
                </span>
              </div>
              <p className="text-[14px] leading-relaxed text-ink">{h.content}</p>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
