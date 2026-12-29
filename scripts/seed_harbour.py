"""Seed Harbour with a synthetic Canadian banking dataset, through the real ingestion pipeline.

Every document goes through Harbour's `/ingest`, so it gets the full governed treatment: quality
gates, PII detection and vaulting, chunking, embedding, lineage, and an audit row. Nothing is written
to the database directly.

Idempotent: Harbour rejects duplicate content by hash, so re-running skips whatever is already loaded.

Usage (Harbour must be running, for example via scripts/dev.sh):
    python scripts/seed_harbour.py
    HARBOUR_URL=http://localhost:8001 python scripts/seed_harbour.py

Stdlib only, so it runs with any Python and needs no virtual environment. If .env sets a real
NORTHSTAR_SERVICE_KEY, load it first: uv run --env-file .env python scripts/seed_harbour.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

HARBOUR_URL = os.getenv("HARBOUR_URL", "http://localhost:8001").rstrip("/")
ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "services" / "harbour-data" / "seed" / "datasets.json"

# Loaded by path, because importing the package would need pydantic.
_spec = importlib.util.spec_from_file_location(
    "northstar_identity", ROOT / "packages" / "contracts" / "src" / "northstar_contracts" / "identity.py"
)
identity = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = identity
_spec.loader.exec_module(identity)


def _post_ingest(doc: dict) -> tuple[str, str]:
    """Return (status, detail). status is one of: seeded, skipped, failed."""
    body = {
        "id": doc["id"],
        "source": doc["source"],
        "content": doc["content"],
        "created_at": datetime.now(UTC).isoformat(),
        "entitlements": doc["entitlements"],
    }
    req = urllib.request.Request(
        f"{HARBOUR_URL}/ingest",
        data=json.dumps(body).encode(),
        headers={
            "content-type": "application/json",
            identity.HEADER: identity.sign("seed-script@northstar.test", doc["entitlements"]),
        },
        method="POST",
    )
    try:
        # URL is the operator-provided HARBOUR_URL, scheme-checked in main() to http(s) only.
        with urllib.request.urlopen(req, timeout=60) as resp:  # nosemgrep
            payload = json.loads(resp.read())
        return "seeded", f"{payload['pii_redacted_count']} PII masked, {payload['chunks_indexed']} chunks"
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        if e.code == 422 and "duplicate" in detail.lower():
            return "skipped", "already loaded"
        return "failed", f"HTTP {e.code}: {detail[:200]}"
    except urllib.error.URLError as e:
        return "failed", f"cannot reach Harbour at {HARBOUR_URL} ({e.reason})"


def main() -> int:
    if not HARBOUR_URL.startswith(("http://", "https://")):
        print(f"HARBOUR_URL must be an http(s) URL, got: {HARBOUR_URL!r}")
        return 2
    docs = json.loads(DATASETS.read_text(encoding="utf-8"))
    print(f"Seeding {len(docs)} documents into Harbour at {HARBOUR_URL}\n")
    counts = {"seeded": 0, "skipped": 0, "failed": 0}
    for doc in docs:
        status, detail = _post_ingest(doc)
        counts[status] += 1
        mark = {"seeded": "+", "skipped": "=", "failed": "!"}[status]
        print(f"  [{mark}] {doc['id']:<28} {status:<8} {detail}")
    print(f"\nDone: {counts['seeded']} seeded, {counts['skipped']} skipped, {counts['failed']} failed.")
    # A failure to reach the service is worth a non-zero exit; duplicates are not.
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
