"""Asks Harbour and Navigator for their part of the evidence, as the person who is signed in."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Protocol

import httpx
from northstar_contracts.evidence import PillarEvidence
from northstar_contracts.http import service_client
from northstar_contracts.identity import outbound_headers
from pydantic import ValidationError

logger = logging.getLogger("lighthouse.pillars")


class Pillars(Protocol):
    def evidence(self, since: date, until: date) -> dict[str, PillarEvidence | None]: ...


class HttpPillars:
    def __init__(self, harbour_url: str, navigator_url: str) -> None:
        self._urls = {"Harbour": f"{harbour_url}/evidence", "Navigator": f"{navigator_url}/v1/evidence"}
        self._http = service_client(60.0)  # each one reads its whole log

    def evidence(self, since: date, until: date) -> dict[str, PillarEvidence | None]:
        """None for one that did not answer. The file has to say so, and not leave it out."""
        headers = outbound_headers()  # read here: the threads below do not know who is signed in
        days = {"since": since.isoformat(), "until": until.isoformat()}

        def ask(url: str) -> PillarEvidence | None:
            try:
                r = self._http.get(url, params=days, headers=headers)
                r.raise_for_status()
                return PillarEvidence.model_validate_json(r.content)
            except (httpx.HTTPError, ValidationError) as e:
                logger.warning("no evidence from %s: %s", url, type(e).__name__)
                return None

        with ThreadPoolExecutor(len(self._urls)) as pool:
            return dict(zip(self._urls, pool.map(ask, self._urls.values()), strict=True))
