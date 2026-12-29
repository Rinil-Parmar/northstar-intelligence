# packages/contracts - Shared Cross-Pillar Contracts

Typed request/response schemas for every cross-pillar call. Pillars depend on these contracts, **not**
on each other's internal modules. Published as the `northstar_contracts` Python package and consumed via
a uv path dependency.

## Schemas (T-007)
- `identity`: the signed user every pillar checks (`sign`, `verify`, `protect`, `outbound_headers`).
- `audit_chain`: seals an audit table so tampering shows (`AuditChain`). Needs SQLAlchemy, so only services import it.
- `http`: the kept-open client for calls between services (`service_client`). Needs httpx.
- `pii`: finds and masks private data (`find_pii`, `mask_pii`), shared so every pillar agrees on it.
- `harbour`: `SearchRequest`, `SearchHit`, `DocumentRead`, `SearchResponse` (Harbour `POST /search`), `DocumentAccessRequest`,
  `DocumentAccess` (Harbour `POST /documents/readable`).
- `lighthouse`: `InferenceRequest`, `InferenceResponse` (Lighthouse `POST /v1/inference`), and `InferenceEvent`
  (`InferenceDelta`, `InferenceDone`, `InferenceStreamError`) for `POST /v1/inference/stream`.
- `navigator`: `AskRequest`, `Citation`, `AskResponse` (Navigator `POST /v1/ask`, the closed loop).

This is a **shared root** path: per `AGENTS.md` section 4 it may not be edited while another task is
`IN_PROGRESS`.

## Use it from a service
```toml
# in the service's pyproject.toml
dependencies = ["northstar-contracts"]

[tool.uv.sources]
northstar-contracts = { path = "../../packages/contracts", editable = true }
```
