"""FastAPI surface for Harbour ingestion and the PII vault.

Build with create_app(). Run as a server with:
    uvicorn harbour_data.api:create_app --factory
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import date
from typing import Annotated

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from northstar_contracts import DocumentAccess, DocumentAccessRequest
from northstar_contracts import SearchRequest as SearchContract
from northstar_contracts.evidence import PillarEvidence, whole_days
from northstar_contracts.identity import current_identity, protect
from northstar_contracts.pii import mask_pii, strip_invisible
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import sessionmaker

from .audit import count_audit, evidence, list_audit, record_audit
from .catalog import NotEntitled, document_detail, readable_among, readable_documents
from .catalog import catalog as build_catalog
from .config import Settings, get_settings
from .db import AUDIT_CHAIN, DocRegistry, VaultSource, init_db, make_engine, make_session_factory
from .document_scan import DocumentScanner, LighthouseScanner
from .embeddings import DeterministicEmbeddingClient, EmbeddingClient, LiteLLMEmbeddingClient
from .index import SEARCH_MODES, gather, index_document
from .loaders import LoaderError, extract
from .pii import detect, mask
from .quality import run_quality_gates
from .rbac import can_access, validate_entitlements
from .telemetry import current_trace_id, setup_telemetry
from .vault import Vault

logger = logging.getLogger("harbour.api")


class IngestRequest(BaseModel):
    id: str
    source: str
    content: str
    created_at: str
    entitlements: list[str]


class DetokenizeRequest(BaseModel):
    token: str
    doc_id: str
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)]


class SearchRequest(SearchContract):
    # `roles` may narrow the caller's signed roles, never widen them.
    mode: str = "hybrid"  # keyword | vector | hybrid


def create_app(
    session_factory: sessionmaker | None = None,
    settings: Settings | None = None,
    embed_client: EmbeddingClient | None = None,
    scanner: DocumentScanner | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    scanner = scanner or LighthouseScanner(settings.lighthouse_base_url)
    if session_factory is None:
        engine = make_engine(settings.database_url)
        init_db(engine)
        session_factory = make_session_factory(engine)
    if embed_client is None:
        flag = os.getenv("NORTHSTAR_OFFLINE_EMBEDDINGS", "").strip().lower() in ("1", "true", "yes", "on")
        offline = flag or not settings.litellm_api_key
        if offline:
            logger.warning(
                "No LiteLLM key configured: using deterministic offline embeddings (demo quality). "
                "Set a LiteLLM key for real embeddings."
            )
            embed_client = DeterministicEmbeddingClient()
        else:
            embed_client = LiteLLMEmbeddingClient(
                settings.litellm_base_url, settings.litellm_api_key, settings.embedding_model
            )

    vault = Vault(session_factory, settings.vault_encryption_key)
    app = FastAPI(title="Harbour Data Service")
    protect(app)
    setup_telemetry(app, "harbour-data")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    def deny(what: str) -> None:
        """Log a refusal with the name of the person refused."""
        record_audit(
            session_factory,
            trace_id=current_trace_id() or str(uuid.uuid4()),
            policy_decision="denied",
            detail=f"{current_identity().email} {what}",
        )

    def _ingest(payload: dict) -> dict:
        """The one governed ingestion path: quality gates, PII vault, RBAC, index, audit.
        Both the text endpoint and the file endpoint funnel through here, so governance is
        never special-cased per input format."""
        trace_id = current_trace_id() or str(uuid.uuid4())
        result, doc = run_quality_gates(payload, session_factory, settings.freshness_max_age_days)
        if not result.passed or doc is None:
            record_audit(
                session_factory,
                trace_id=trace_id,
                policy_decision="reject",
                detail="; ".join(result.reasons),
            )
            raise HTTPException(status_code=422, detail={"trace_id": trace_id, "reasons": result.reasons})

        try:
            validate_entitlements(doc.entitlements)
        except ValueError as e:
            record_audit(
                session_factory, trace_id=trace_id, policy_decision="reject", detail=str(e)
            )
            raise HTTPException(
                status_code=422, detail={"trace_id": trace_id, "reasons": [str(e)]}
            ) from e

        me = current_identity()
        not_mine = sorted(set(doc.entitlements) - set(me.roles))
        if not_mine:
            deny(f"tried to publish '{doc.id}' to roles they do not hold: {', '.join(not_mine)}")
            reason = f"You can only publish to roles you hold. You do not hold: {', '.join(not_mine)}."
            raise HTTPException(status_code=403, detail={"trace_id": trace_id, "reasons": [reason]})

        try:
            scan = scanner.scan(doc.content)
        except httpx.HTTPError as e:
            # Not stored unchecked: one bad document would reach every question that retrieves it.
            logger.exception("the document scan failed: doc=%s", doc.id)
            reason = "The safety scan is not available, so the document was not stored. Try again."
            raise HTTPException(status_code=502, detail={"trace_id": trace_id, "reasons": [reason]}) from e
        if scan.decision != "allow":
            record_audit(
                session_factory,
                trace_id=trace_id,
                policy_decision="quarantine",
                detail=f"{me.email} tried to publish '{doc.id}': {'; '.join(scan.reasons)}",
            )
            raise HTTPException(status_code=422, detail={"trace_id": trace_id, "reasons": scan.reasons})

        content = strip_invisible(doc.content)
        spans = detect(content)
        issued: set[str] = set()

        def tokenize(entity_type: str, value: str) -> str:
            token = vault.tokenize(entity_type, value)
            issued.add(token)
            return token

        masked = mask(content, spans, tokenize)

        with session_factory() as s:
            s.add(
                DocRegistry(
                    content_hash=result.content_hash,
                    doc_id=doc.id,
                    entitlements=",".join(doc.entitlements),
                )
            )
            s.add_all(
                VaultSource(token=t, doc_id=doc.id, entitlements=",".join(doc.entitlements))
                for t in issued
            )
            s.commit()

        # Index the masked content, so the retrievable chunks never carry raw PII.
        chunks_indexed = index_document(
            session_factory, embed_client, doc_id=doc.id, content=masked, entitlements=doc.entitlements
        )

        record_audit(
            session_factory,
            trace_id=trace_id,
            policy_decision="allow",
            pii_redacted_count=len(spans),
            detail=f"entities={[sp.entity_type for sp in spans]}; chunks={chunks_indexed}; by={me.email}",
        )
        return {
            "trace_id": trace_id,
            "masked_content": masked,
            "pii_redacted_count": len(spans),
            "entitlements": doc.entitlements,
            "entities": [sp.entity_type for sp in spans],
            "chunks_indexed": chunks_indexed,
        }

    @app.post("/ingest")
    def ingest(req: IngestRequest) -> dict:
        return _ingest(req.model_dump())

    @app.post("/ingest/file")
    async def ingest_file(
        file: UploadFile = File(...),
        id: str = Form(...),
        created_at: str = Form(...),
        source: str = Form("file-upload"),
        entitlements: str = Form(""),
    ) -> dict:
        trace_id = current_trace_id() or str(uuid.uuid4())
        data = await file.read()
        try:
            ex = extract(file.filename or id, file.content_type, data)
        except LoaderError as e:
            record_audit(
                session_factory, trace_id=trace_id, policy_decision="reject", detail=f"loader: {e}"
            )
            raise HTTPException(
                status_code=422, detail={"trace_id": trace_id, "reasons": [str(e)]}
            ) from e

        roles = [r.strip() for r in entitlements.split(",") if r.strip()]
        payload = {
            "id": id,
            "source": source,
            "content": ex.text,
            "created_at": created_at,
            "entitlements": roles,
        }
        out = _ingest(payload)
        out["extraction"] = {"kind": ex.kind, "pages": ex.pages, "ocr_used": ex.ocr_used}
        return out

    @app.get("/catalog")
    def catalog(limit: int | None = None, offset: int = 0, tag: str | None = None) -> dict:
        if limit is not None:
            limit = min(max(limit, 1), 200)
        return build_catalog(session_factory, limit, max(offset, 0), tag)

    @app.get("/documents")
    def documents(q: str = "", limit: int = 20) -> dict:
        """The documents this person may read, for choosing what a notebook answers from."""
        found = readable_documents(session_factory, current_identity().roles, q, min(max(limit, 1), 100))
        logger.info("documents listed: shown=%s total=%s", len(found["documents"]), found["total"])
        return found

    @app.post("/documents/readable", response_model=DocumentAccess)
    def readable(req: DocumentAccessRequest) -> DocumentAccess:
        """Navigator asks this before it shows a page that was written from these documents."""
        found = readable_among(session_factory, current_identity().roles, req.doc_ids)
        logger.info("document access checked: asked=%s readable=%s", len(set(req.doc_ids)), len(found))
        return DocumentAccess(readable=found)

    @app.get("/document/{doc_id}")
    def document(doc_id: str) -> dict:
        try:
            detail = document_detail(session_factory, doc_id, current_identity().roles)
        except NotEntitled as e:
            deny(f"tried to open '{doc_id}' without a role for it")
            raise HTTPException(status_code=403, detail="Your roles do not cover this document.") from e
        if detail is None:
            raise HTTPException(status_code=404, detail="document not found")
        return detail

    @app.post("/detokenize")
    def detokenize(req: DetokenizeRequest) -> dict:
        """Unmask one value. The document it was issued for decides who may see it, and the audit row is
        written before the value leaves, so there is no such thing as an unrecorded reveal."""
        me = current_identity()
        with session_factory() as s:
            source = s.get(VaultSource, (req.token, req.doc_id))
        if source is None:
            deny(f"tried to unmask a token that was not issued for '{req.doc_id}'")
            raise HTTPException(status_code=404, detail="This value does not belong to this document.")
        if not can_access(me.roles, source.entitlements.split(",")):
            deny(f"tried to unmask {req.token} in '{req.doc_id}' without a role for it")
            raise HTTPException(status_code=403, detail="Your roles do not cover this document.")
        value = vault.detokenize(req.token)
        if value is None:
            raise HTTPException(status_code=404, detail="unknown token")
        reason = mask(req.reason, detect(req.reason), lambda entity_type, _: f"[{entity_type}]")
        record_audit(
            session_factory,
            trace_id=current_trace_id() or str(uuid.uuid4()),
            policy_decision="reveal",
            detail=f"{me.email} unmasked {req.token} in '{req.doc_id}': {reason}",
        )
        return {"value": value}

    @app.get("/audit")
    def audit_trail(limit: int = 50, trace_id: str | None = None, offset: int = 0) -> dict:
        limit = min(max(limit, 1), 200)
        offset = max(offset, 0)
        return {
            "entries": list_audit(session_factory, limit, trace_id, offset),
            "total": count_audit(session_factory, trace_id),
            "limit": limit,
            "offset": offset,
        }

    @app.get("/audit/traces")
    def audit_traces(limit: int = 500) -> dict:
        """The newest requests, one entry each, for the trace list in Observability."""
        return {"traces": AUDIT_CHAIN.traces(session_factory, min(max(limit, 1), 500))}

    @app.get("/audit/verify")
    def verify_audit() -> dict:
        # Reads the whole log, so it is for Compliance and not something a page calls on its own.
        if "Compliance" not in current_identity().roles:
            raise HTTPException(status_code=403, detail={"reasons": ["Only Compliance can check the audit log."]})
        return AUDIT_CHAIN.verify(session_factory)

    @app.get("/evidence")
    def evidence_for(since: date, until: date) -> PillarEvidence:
        """Lighthouse asks for this when Compliance opens the OSFI E-23 evidence."""
        if "Compliance" not in current_identity().roles:
            raise HTTPException(status_code=403, detail={"reasons": ["Only Compliance can see the evidence."]})
        found = evidence(session_factory, *whole_days(since, until))
        logger.info("evidence given: %s to %s", since, until)
        return found

    @app.post("/search")
    def search_endpoint(req: SearchRequest) -> dict:
        if req.mode not in SEARCH_MODES:
            raise HTTPException(status_code=422, detail=f"mode must be one of {list(SEARCH_MODES)}")
        trace_id = current_trace_id() or str(uuid.uuid4())
        roles = current_identity().narrow(req.roles)
        # The query is sent out for embedding, so private data in it is masked first.
        query, _ = mask_pii(req.query)
        found = gather(
            session_factory,
            embed_client,
            query=query,
            roles=roles,
            top_k=req.top_k,
            mode=req.mode,
            doc_ids=req.doc_ids,
            context=mask_pii(req.context)[0] if req.context else None,
            neighbours=req.neighbours,
            whole_up_to=req.whole_up_to,
        )
        hits = found.hits
        chosen = "all" if req.doc_ids is None else len(req.doc_ids)
        logger.info("search resolved: roles=%s chosen=%s hits=%s", roles, chosen, len(hits))
        # Audit the retrieve step so a closed-loop trace shows the Harbour side, not only Lighthouse.
        record_audit(
            session_factory,
            trace_id=trace_id,
            policy_decision="retrieve",
            detail=f"roles={roles}; hits={len(hits)}; query_chars={len(req.query)}; chosen={chosen}",
        )
        return {
            "trace_id": trace_id,
            "hits": [
                {
                    "doc_id": h.doc_id,
                    "chunk_index": h.chunk_index,
                    "content": h.content,
                    "score": h.score,
                }
                for h in hits
            ],
            "documents": [{"doc_id": d, "read": read, "total": total} for d, read, total in found.documents],
            "unavailable": found.unavailable,
        }

    return app
