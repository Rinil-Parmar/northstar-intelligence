import { keepPreviousData, QueryCache, QueryClient, queryOptions } from "@tanstack/react-query";

import { PAGE_SIZE } from "@/components/Pager";
import { saving } from "@/lib/page-save";
import type {
  AgentInfo,
  AgentRegistryResponse,
  AgentRunHistory,
  AuditEntry,
  CatalogResponse,
  ControlChangeList,
  CreditPortfolio,
  CreditPortfolioView,
  CreditReview,
  CreditReviewList,
  EvidenceReport,
  GuardrailsResponse,
  KillSwitchState,
  MetricsResponse,
  ModelInfo,
  NotebookDetail,
  NotebookSummary,
  PageDetail,
  PageList,
  PageListView,
  ReadableDocument,
  TraceDetailResponse,
  TracesResponse,
} from "@/lib/types";

// Everything the screens read from the server, in one place. A screen shows the copy in memory at once and
// always checks for a newer one, so going back to a page is instant and never stays out of date. The copy
// lives in this tab's memory only: signing in or out reloads the page, which empties it.

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly reason?: string, // what the service said, in words for the user
  ) {
    super(`Request failed (${status})`);
  }
}

export async function reasonOf(r: Response): Promise<string | undefined> {
  const data = await r.json().catch(() => null);
  return data?.detail?.reasons?.[0];
}

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new ApiError(r.status, await reasonOf(r));
  return (await r.json()) as T;
}

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      // The session ended. A full page load also empties everything held in memory.
      onError: (e) => {
        if (e instanceof ApiError && e.status === 401) window.location.assign("/login");
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 5_000, // two screens asking within 5 seconds share one request
        retry: (count, e) => count < 1 && !(e instanceof ApiError && e.status < 500),
        networkMode: "always", // the services can be on this machine, which works without the internet
      },
    },
  });
}

// Revealed private data and opened documents are not in this file, because each view is audited.
const get = <T>(url: string) => () => getJson<T>(url);
const pageOf = (page: number) => ({ limit: String(PAGE_SIZE), offset: String((page - 1) * PAGE_SIZE) });

export const queries = {
  health: () => queryOptions({ queryKey: ["health"], queryFn: get<Record<"harbour" | "lighthouse" | "navigator", boolean>>("/api/health") }),

  notebooks: () => queryOptions({ queryKey: ["notebooks"], queryFn: get<NotebookSummary[]>("/api/notebooks") }),
  notebook: (id: string) =>
    queryOptions({ queryKey: ["notebook", id], queryFn: get<NotebookDetail>(`/api/notebooks/${encodeURIComponent(id)}`) }),

  documents: (search: string) =>
    queryOptions({
      queryKey: ["documents", search],
      queryFn: get<{ documents: ReadableDocument[]; total: number }>(`/api/documents?${new URLSearchParams({ q: search })}`),
      placeholderData: keepPreviousData,
    }),

  pages: (view: PageListView, page: number, search: string) =>
    queryOptions({
      queryKey: ["pages", view, page, search],
      queryFn: get<PageList>(`/api/pages?${new URLSearchParams({ ...pageOf(page), view, q: search })}`),
      placeholderData: keepPreviousData,
    }),
  // Read with useLive: a page opened for editing must never start from an old copy.
  page: (id: string, version: number | null) =>
    queryOptions({
      queryKey: ["page", id, version],
      queryFn: async () => {
        await saving(id); // a save from a moment ago may still be on its way
        return getJson<PageDetail>(`/api/pages/${encodeURIComponent(id)}${version ? `?version=${version}` : ""}`);
      },
      refetchOnWindowFocus: false, // it would pull the page away from someone who is writing
      refetchOnReconnect: false,
    }),

  creditReviews: (page: number, search: string) =>
    queryOptions({
      queryKey: ["credit-reviews", page, search],
      queryFn: get<CreditReviewList>(`/api/credit-reviews?${new URLSearchParams({ ...pageOf(page), q: search })}`),
      placeholderData: keepPreviousData,
    }),
  creditPortfolio: (view: CreditPortfolioView, page: number, search: string) =>
    queryOptions({
      queryKey: ["credit-reviews", "portfolio", view, page, search],
      queryFn: get<CreditPortfolio>(`/api/credit-reviews/portfolio?${new URLSearchParams({ ...pageOf(page), view, q: search })}`),
      placeholderData: keepPreviousData,
    }),
  // Read with useLive: figures are corrected here, so it must never start from an old copy.
  creditReview: (id: string) =>
    queryOptions({
      queryKey: ["credit-review", id],
      queryFn: get<CreditReview>(`/api/credit-reviews/${encodeURIComponent(id)}`),
      refetchOnWindowFocus: false, // the numbers must not change under an open correction
      refetchOnReconnect: false,
    }),

  agents: () => queryOptions({ queryKey: ["agents"], queryFn: get<AgentInfo[]>("/api/agents") }),
  agentRuns: (page: number) =>
    queryOptions({
      queryKey: ["agent-runs", page],
      queryFn: get<AgentRunHistory>(`/api/agents/runs?${new URLSearchParams(pageOf(page))}`),
      placeholderData: keepPreviousData,
    }),

  catalog: () => queryOptions({ queryKey: ["catalog", "all"], queryFn: get<CatalogResponse>("/api/catalog") }),
  catalogPage: (page: number, tag: string | null) =>
    queryOptions({
      queryKey: ["catalog", page, tag],
      queryFn: get<CatalogResponse>(`/api/catalog?${new URLSearchParams({ ...pageOf(page), ...(tag ? { tag } : {}) })}`),
      placeholderData: keepPreviousData,
    }),

  registry: () => queryOptions({ queryKey: ["registry"], queryFn: get<{ models: ModelInfo[] }>("/api/registry") }),
  metrics: () => queryOptions({ queryKey: ["metrics"], queryFn: get<MetricsResponse>("/api/metrics") }),
  audit: (page: number, stopped: boolean) =>
    queryOptions({
      queryKey: ["audit", page, stopped],
      queryFn: get<{ entries: AuditEntry[]; total: number }>(
        `/api/audit?${new URLSearchParams({ ...pageOf(page), stopped: String(stopped) })}`,
      ),
      placeholderData: keepPreviousData,
    }),
  traces: (page: number, show: string) =>
    queryOptions({
      queryKey: ["traces", page, show],
      queryFn: get<TracesResponse>(`/api/traces?${new URLSearchParams({ ...pageOf(page), show })}`),
      placeholderData: keepPreviousData,
    }),
  trace: (id: string) =>
    queryOptions({ queryKey: ["trace", id], queryFn: get<TraceDetailResponse>(`/api/traces/${encodeURIComponent(id)}`) }),

  // Approvals and stop switches: read these with useLive, which never shows an old copy.
  guardrails: () => queryOptions({ queryKey: ["controls", "guardrails"], queryFn: get<GuardrailsResponse>("/api/guardrails") }),
  agentRegistry: () =>
    queryOptions({ queryKey: ["controls", "agents"], queryFn: get<AgentRegistryResponse>("/api/agent-registry") }),
  killSwitch: (agentId: string) =>
    queryOptions({
      queryKey: ["controls", "switch", agentId],
      queryFn: get<KillSwitchState>(`/api/killswitch/${encodeURIComponent(agentId)}`),
    }),
  // Under "controls", because every control change can alter it.
  evidence: (since: string, until: string) =>
    queryOptions({
      queryKey: ["controls", "evidence", since, until],
      queryFn: get<EvidenceReport>(`/api/evidence?${new URLSearchParams({ since, until })}`),
    }),
  changes: () => queryOptions({ queryKey: ["approvals", "changes"], queryFn: get<ControlChangeList>("/api/changes") }),
  pageReviews: () =>
    queryOptions({ queryKey: ["approvals", "pages"], queryFn: get<PageList>("/api/pages?view=review&limit=50") }),
  reviews: () => queryOptions({ queryKey: ["approvals", "runs"], queryFn: get<AgentRunHistory>("/api/agents/reviews") }),
};

// After a page moved: saved, sent for review, decided or deleted.
export function refreshPages(qc: QueryClient) {
  return Promise.all([["pages"], ["approvals", "pages"]].map((queryKey) => qc.invalidateQueries({ queryKey })));
}

// After a control was changed, or a change was asked for or decided.
export function refreshControls(qc: QueryClient) {
  return Promise.all(["controls", "approvals", "audit", "metrics"].map((k) => qc.invalidateQueries({ queryKey: [k] })));
}
