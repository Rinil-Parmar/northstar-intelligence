from __future__ import annotations

from harbour_data.db import PiiVaultEntry
from harbour_data.vault import Vault


def test_token_is_deterministic_and_reversible(session_factory, settings):
    vault = Vault(session_factory, settings.vault_encryption_key)
    t1 = vault.tokenize("CA_SIN", "046 454 286")
    t2 = vault.tokenize("CA_SIN", "046454286")  # same value, different formatting
    assert t1 == t2
    assert vault.detokenize(t1) == "046 454 286"


def test_original_is_encrypted_at_rest(session_factory, settings):
    vault = Vault(session_factory, settings.vault_encryption_key)
    token = vault.tokenize("CREDIT_CARD", "4111 1111 1111 1111")
    with session_factory() as s:
        row = s.get(PiiVaultEntry, token)
    assert row is not None
    assert b"4111" not in row.ciphertext
    assert row.last4 == "1111"
    assert vault.detokenize(token) == "4111 1111 1111 1111"


def test_unknown_token_returns_none(session_factory, settings):
    vault = Vault(session_factory, settings.vault_encryption_key)
    assert vault.detokenize("tok_ca_sin_doesnotexist") is None
