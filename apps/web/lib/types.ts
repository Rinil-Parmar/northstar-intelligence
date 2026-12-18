// Mirrors the cross-pillar shapes in packages/contracts for the browser tier.
export interface Citation {
  doc_id: string;
  chunk_index: number;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  trace_id: string;
  grounded: boolean;
  model_id: string | null;
}

export interface SearchHit {
  doc_id: string;
  chunk_index: number;
  content: string;
  score: number;
}

export interface SearchResponse {
  hits: SearchHit[];
}

export interface ModelInfo {
  model_id: string;
  owner: string;
  risk_tier: number;
  purpose: string;
}

export interface RegistryResponse {
  models: ModelInfo[];
}
