# services/harbour-data - Harbour (Trusted Data)

Data foundation: ingestion + quality gates, Presidio PII vault (Canadian SIN → reversible tokens),
row-level RBAC entitlements, hybrid BM25 + pgvector index, and document lineage. **No code yet** (T-003).

Exposes a retrieval API that requires caller role entitlements and applies RBAC before returning chunks.
