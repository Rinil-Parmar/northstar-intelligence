from __future__ import annotations

from harbour_data.pii import detect, luhn_valid, mask


def test_luhn_valid_and_invalid():
    assert luhn_valid("046454286")  # a valid test SIN
    assert not luhn_valid("111111111")


def test_detects_valid_sin():
    spans = detect("Please file under SIN 046 454 286 today.")
    assert any(s.entity_type == "CA_SIN" for s in spans)


def test_ignores_invalid_sin():
    spans = detect("The code 111 111 111 is not a real SIN.")
    assert not any(s.entity_type == "CA_SIN" for s in spans)


def test_detects_credit_card():
    spans = detect("Charge card 4111 1111 1111 1111 for the order.")
    assert any(s.entity_type == "CREDIT_CARD" for s in spans)


def test_detects_bank_account():
    spans = detect("Deposit to account 12345-003-4567890 by Friday.")
    assert any(s.entity_type == "CA_BANK_ACCOUNT" for s in spans)


def test_mask_removes_original():
    text = "SIN 046 454 286 on record."
    masked = mask(text, detect(text), lambda entity, value: f"<{entity}>")
    assert "046 454 286" not in masked
    assert "<CA_SIN>" in masked
