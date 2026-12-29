"""Reversible PII tokenization vault.

Tokens are deterministic (keyed HMAC), so the same value maps to the same token
(useful for dedup and joins). The original value is stored Fernet-encrypted at
rest and only recoverable via detokenize.
"""

from __future__ import annotations

import hashlib
import hmac
import re

from cryptography.fernet import Fernet
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker

from .db import PiiVaultEntry


class Vault:
    def __init__(self, session_factory: sessionmaker, encryption_key: str) -> None:
        if not encryption_key:
            raise ValueError("VAULT_ENCRYPTION_KEY is not set")
        self._fernet = Fernet(encryption_key)
        self._hmac_key = hashlib.sha256(b"northstar-vault:" + encryption_key.encode()).digest()
        self._sf = session_factory

    @staticmethod
    def _normalize(value: str) -> str:
        # Letters matter where there are any: two emails can hold the same digits and be different people.
        if any(c.isalpha() for c in value):
            return re.sub(r"\s", "", value).lower()
        return re.sub(r"\D", "", value) or value

    def token_for(self, entity_type: str, value: str) -> str:
        norm = self._normalize(value)
        digest = hmac.new(
            self._hmac_key, f"{entity_type}:{norm}".encode(), hashlib.sha256
        ).hexdigest()[:24]
        return f"tok_{entity_type.lower()}_{digest}"

    def tokenize(self, entity_type: str, value: str) -> str:
        token = self.token_for(entity_type, value)
        last4 = re.sub(r"\D", "", value)[-4:] if entity_type == "CREDIT_CARD" else None
        ciphertext = self._fernet.encrypt(value.encode())
        with self._sf() as s:
            stmt = (
                pg_insert(PiiVaultEntry)
                .values(token=token, entity_type=entity_type, ciphertext=ciphertext, last4=last4)
                .on_conflict_do_nothing(index_elements=["token"])
            )
            s.execute(stmt)
            s.commit()
        return token

    def detokenize(self, token: str) -> str | None:
        with self._sf() as s:
            row = s.get(PiiVaultEntry, token)
            if row is None:
                return None
            return self._fernet.decrypt(row.ciphertext).decode()
