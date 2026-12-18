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

// Knowledge Agents (Navigator T-011). Mirrors navigator_engine.models.
export interface AgentInfo {
  key: string;
  name: string;
  description: string;
  roles: string[];
}

export interface HumanDecision {
  action: string;
  note: string;
}

export interface AgentRunResponse {
  agent_key: string;
  thread_id: string;
  trace_id: string;
  status: string; // completed | awaiting_human | refused
  answer: string | null;
  assessment: string | null;
  citations: Citation[];
  grounded: boolean;
  flagged: boolean;
  model_id: string | null;
  decision: HumanDecision | null;
  review: Record<string, unknown> | null;
}
