// Mirrors the cross-pillar shapes in packages/contracts for the browser tier.
export interface Citation {
  doc_id: string;
  chunk_index: number;
  number?: number | null; // the [n] in the answer's text that points here
}

// How much of one document an answer read.
export interface DocumentRead {
  doc_id: string;
  read: number;
  total: number;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  trace_id: string;
  grounded: boolean;
  model_id: string | null;
}

// Navigator notebooks (T-022): saved, user-scoped conversations.
export interface NotebookMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  trace_id: string | null;
  model_id: string | null;
  grounded: boolean;
  partial: boolean; // only part of the question was in the documents
  citations: Citation[];
  // What the answer was allowed to read (doc_ids null: everything) and what it did read.
  scope: { doc_ids: string[] | null; documents: DocumentRead[]; unavailable: string[] } | null;
  status: "answered" | "stopped" | "blocked" | "halted" | "throttled" | "failed";
  created_at: string | null;
}

export interface NotebookSummary {
  id: string;
  title: string;
  owner: string;
  doc_ids: string[] | null; // the documents it answers from; null means all of them
  message_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface NotebookDetail extends NotebookSummary {
  messages: NotebookMessage[];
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
  approver_role: string | null; // who signs off a paused run
}

// A persisted agent run (T-033): an AgentRunResponse plus its stored identity and audit fields.
export interface StoredRun extends AgentRunResponse {
  id: string;
  question: string;
  owner: string;
  can_decide: boolean; // the viewer may sign it off: right role, and not the person who started it
  decided_by: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AgentRunHistory {
  runs: StoredRun[];
  total: number;
}

// Lighthouse control-plane panels (T-015 Slice B). Mirrors the /v1 read endpoints.
export interface AuditEntry {
  trace_id: string;
  agent_id: string;
  model_id: string | null;
  policy_decision: string; // allow | block | quarantine | halt
  pii_redacted_count: number;
  detail: string | null;
  created_at: string | null;
}

export interface ModelShare {
  model_id: string;
  count: number;
  tokens: number;
  share: number;
}

export interface MetricsResponse {
  total_requests: number;
  by_decision: Record<string, number>;
  by_model: ModelShare[];
  pii_redacted_total: number;
  cost_rates: Record<string, number>;
  routes: Record<string, string>;
  // This calendar month (UTC). The counts above are since day one.
  tokens_used: number;
  token_budget: number;
  tokens_remaining: number;
  cost_usd: number;
  budget_resets_on?: string;
  budget_low?: boolean; // 80% is used
  budget_raised?: { normal: number; asked_by: string; approved_by: string } | null; // only for this month
  // Since day one. Added up from the audit log, so it never starts again.
  tokens_total?: number;
  cost_usd_total?: number;
  rate_limit_per_min?: number;
  rate_limit_per_person?: number;
}

// Agent inventory (Lighthouse T-027): the governance registry for agent caller identities.
export interface AgentRegistryEntry {
  agent_id: string;
  name: string;
  owner: string;
  purpose: string;
  risk_tier: number;
  entitlements: string[];
  status: string;
  tripped: boolean;
  registered: boolean;
}

export interface UnregisteredAgent {
  agent_id: string;
  tripped: boolean;
  registered: boolean;
}

export interface AgentRegistryResponse {
  agents: AgentRegistryEntry[];
  unregistered: UnregisteredAgent[];
}

export interface GuardrailInfo {
  key: string;
  name: string;
  stage: string; // input | document | output
  action: string; // block | quarantine | mask
  rules: number;
  entities?: string[];
  patterns?: string[];
  enabled: boolean;
  version: number;
  updated_by?: string | null;
  updated_at?: string | null;
  note?: string | null;
}

// A control change waiting for, or decided by, a second person in Compliance.
export interface ControlChange {
  id: string;
  kind: "guardrail" | "agent" | "review" | "budget";
  target: string;
  turn_on: boolean;
  reason: string;
  proposed_by: string;
  proposed_at: string;
  status: string; // pending | approved | rejected
  decided_by: string | null;
  decided_at: string | null;
  mine: boolean;
  result: ReviewResult | null; // only for a review
  next_review: string | null;
  tokens: number | null; // only for a budget
}

// The evidence for OSFI E-23, as Lighthouse gathers it.
export type ReviewResult = "fit" | "fit_with_limits" | "not_fit";

export interface ModelTestResult {
  name: string;
  passed: boolean;
  scores: { label: string; value: string }[];
  code_version: string;
  run_by: string;
  at: string | null;
  altered: boolean; // not on the sealed log, so it does not count
}

export interface EvidenceItem {
  id: string;
  kind: "agent" | "model";
  name: string;
  purpose: string;
  risk_tier: number;
  owner: string;
  stopped: boolean;
  developer: string | null;
  origin: string | null;
  version: string | null;
  live_since: string | null;
  depends_on: string[] | null;
  data_sources: string | null;
  approved_uses: string | null;
  limitations: string[] | null;
  review: {
    state: "current" | "outdated" | "overdue" | "altered";
    result: ReviewResult;
    findings: string;
    reviewed_by: string;
    approved_by: string;
    at: string | null;
    next_review: string;
  } | null;
  review_waiting: boolean;
  tests: ModelTestResult[];
  use: { requests: number; stopped: number; cost_usd: number };
  not_counted: string | null; // calls that leave no line on the activity log
}

export interface EvidenceReport {
  since: string;
  until: string;
  gaps: { about: string; text: string }[];
  items: EvidenceItem[];
  changes: { at: string; what: string }[];
  changes_total: number;
  counts: { label: string; count: number }[];
  logs: { name: string; intact: boolean; records: number; problem: string | null }[];
  not_shown: string[];
}

export interface ControlChangeList {
  changes: ControlChange[];
  total: number;
}

export interface AuditCheckResult {
  intact: boolean;
  records: number;
  problem: string | null;
  record_id: number | null;
}

// Something waiting for the signed-in user, whichever service it comes from.
export interface Approval {
  id: string;
  title: string;
  note: string;
  href: string;
}

export interface GuardrailTestResult {
  decision: string; // allow | block | quarantine
  reasons: string[];
  pii_count: number;
}

export interface GuardrailsResponse {
  guardrails: GuardrailInfo[];
}

export interface KillSwitchState {
  agent_id: string;
  tripped: boolean;
  reason: string | null;
  changed_by: string | null;
  changed_at: string | null;
}

// A document the signed-in user may read, for choosing what a notebook answers from.
export interface ReadableDocument {
  doc_id: string;
  passages: number;
  entitlements: string[];
  created_at: string;
}

// Harbour catalog (T-015 Slice C). Read straight back from the trusted-data tables.
export interface Dataset {
  doc_id: string;
  chunks: number;
  entitlements: string[];
  created_at: string | null;
}

export interface CatalogStats {
  documents: number;
  chunks: number;
  pii_tokens: number;
  ingest_allow: number;
  ingest_reject: number;
  quality_score: number | null;
}

export interface CatalogResponse {
  datasets: Dataset[];
  stats: CatalogStats;
  tags?: string[];
  pagination?: { limit: number; offset: number; total: number };
}

// Pages (T-010): written by one person, signed off by another.
export type PageStatus = "draft" | "in_review" | "approved";
export type PageListView = "mine" | "review" | "approved";

export interface PageSummary {
  id: string;
  title: string;
  owner: string;
  mine: boolean;
  version: number;
  status: PageStatus;
  returned: boolean; // a reviewer sent it back
  doc_ids: string[];
  decided_by: string | null;
  at: string;
}

export interface PageList {
  pages: PageSummary[];
  total: number;
}

export interface PageEvent {
  version: number;
  event: "created" | "drafted" | "submitted" | "withdrawn" | "returned" | "approved" | "discarded";
  actor: string;
  note: string | null;
  at: string;
}

// A page that was drafted from a confirmed credit review (T-044).
export interface MemoFacts {
  review_id: string;
  current: boolean; // the review still stands with the figures this was drafted from
  to_write: string[]; // headings a person still has to write under
  summary_changed: boolean; // someone edited what code wrote
  unknown_numbers: { number: string; around: string }[];
  extra_docs: string[];
}

export interface PageDetail {
  id: string;
  owner: string;
  mine: boolean;
  title: string;
  body: Record<string, unknown>; // the editor's document
  doc_ids: string[];
  team: string[]; // who can read it when it has no source documents
  version: number;
  status: PageStatus;
  revision: number;
  note: string | null;
  decided_by: string | null;
  decided_at: string | null;
  updated_at: string;
  can_decide: boolean;
  memo: MemoFacts | null; // null for an ordinary page
  private: string[]; // kinds of private data found in it
  versions: { number: number; status: PageStatus }[];
  history: PageEvent[];
}

// Credit reviews (T-044): the AI copies figures, a person confirms them, code works out the ratios.
export type CreditStatus = "new" | "checking" | "confirmed";
export type CreditOutcome = "pass" | "close" | "breach" | "unknown" | "by_hand" | "unsettled";

export interface CreditReviewList {
  reviews: {
    id: string;
    borrower: string;
    owner: string;
    mine: boolean;
    status: CreditStatus;
    year: number | null;
    limits: Partial<Record<CreditOutcome, number>>;
    updated_at: string;
  }[];
  total: number;
}

// The manager's view: one row for each borrower.
export type CreditPortfolioView = "all" | "breach" | "watch" | "due" | "memo" | "open";

export interface CreditWatch {
  id: number;
  name: string;
  kind: "min" | "max";
  value: string | null;
  printed: string | null;
  outcome: "breach" | "close" | "pass";
  actual: string | null;
  before: string | null; // the year before
  heading: boolean; // the same change again would break the limit
  why: string | null;
}

export interface CreditBorrower {
  borrower: string;
  review_id: string;
  owner: string;
  year: number | null;
  level: "altered" | "breach" | "watch" | "unknown" | "open" | "ok";
  watch: CreditWatch[];
  unknown: number;
  by_hand: number;
  better: number; // ratios, next to the year before
  worse: number;
  next_due: string | null; // a day, such as 2027-03-31
  overdue: boolean;
  due_soon: boolean;
  in_progress: string | null; // a newer review that is not confirmed yet
  memo: { page_id: string; status: PageStatus; current: boolean } | null;
}

export interface CreditPortfolio {
  borrowers: CreditBorrower[];
  total: number;
  counts: Record<CreditPortfolioView, number>;
}

interface CreditEntry {
  printed: string | null; // as the document shows it, null when a person typed it
  doc_id: string | null;
  passage: number | null;
  state: "found" | "unsure" | "accepted" | "entered";
  why: string | null; // why it is unsure
}

export interface CreditFigure extends CreditEntry {
  key: string;
  year: number;
  value: string; // in dollars
  unit: string | null;
}

export interface CreditLimit extends CreditEntry {
  id: number;
  metric: string;
  name: string;
  kind: "min" | "max";
  value: string | null;
  condition: string | null;
}

export interface CreditEvent {
  event: "started" | "read" | "changed" | "confirmed" | "reopened" | "questions" | "deleted";
  actor: string;
  note: string | null;
  at: string;
}

export type CreditTrend = "better" | "worse" | "same";

export interface CreditQuestion {
  id: number;
  question: string;
  why: string;
  facts: string[]; // written by code, from the confirmed figures
  sources: [string, number][]; // document and passage
  useful: boolean | null;
}

export interface CreditReview {
  id: string;
  borrower: string;
  owner: string;
  mine: boolean;
  status: CreditStatus;
  revision: number;
  statement_docs: string[];
  terms_docs: string[];
  documents: { doc_id: string; read: number; total: number }[];
  years: number[]; // newest first
  figures: CreditFigure[];
  limits: CreditLimit[];
  results: {
    years: {
      year: number;
      ebitda: string | null;
      ebitda_why: string | null;
      ratios: Record<string, { value: string | null; why: string | null }>;
      checks: { ok: boolean; text: string }[];
    }[];
    limits: { id: number; outcome: CreditOutcome; actual: string | null; why: string | null }[];
  };
  trends: {
    ratios: Record<string, CreditTrend | null>; // next to the year before, empty when there is only one year
    room: { id: number; percent: number }[]; // how far EBITDA can fall before the limit breaks
  };
  questions: CreditQuestion[];
  concerns: string[];
  open: number; // how many entries still need a person
  names: Record<string, string>;
  metrics: Record<string, { label: string; formula: string }>;
  ebitda_formula: string;
  next_due: string | null; // a day, such as 2027-03-31
  memo: { page_id: string; status: PageStatus } | null;
  history: CreditEvent[];
}

// Observability Trace Explorer (T-017). Audit rows merged across pillars by trace_id.
export interface TraceStepRow {
  pillar: "harbour" | "lighthouse";
  trace_id: string;
  agent_id?: string | null;
  model_id: string | null;
  policy_decision: string; // retrieve | allow | reject | block | quarantine | halt
  pii_redacted_count: number;
  detail: string | null;
  created_at: string | null;
}

export interface TraceSummary {
  trace_id: string;
  kind: "ask" | "retrieve" | "ingest" | "access" | "control";
  pillars: string[];
  decisions: string[];
  final_decision: string;
  steps: number;
  last_at: string | null;
}

export interface TracesResponse {
  traces: TraceSummary[]; // one page of them
  total: number; // how many match, among the newest requests each service returns
  more: boolean; // older requests exist that are not listed
  missing: string[]; // services that did not answer
}

export interface TraceDetailResponse {
  trace_id: string;
  rows: TraceStepRow[];
}

// The governed result of ingesting one document through Harbour.
export interface IngestResult {
  trace_id: string;
  masked_content: string;
  pii_redacted_count: number;
  entitlements: string[];
  entities: string[];
  chunks_indexed: number;
  extraction?: { kind: string; pages: number; ocr_used: boolean };
}

export interface PiiToken {
  token: string;
  entity_type: string;
  last4: string | null;
}

export interface DocumentChunk {
  chunk_index: number;
  content: string;
}

export interface DocumentDetail {
  doc_id: string;
  entitlements: string[];
  created_at: string | null;
  chunks: DocumentChunk[];
  pii: PiiToken[];
}
