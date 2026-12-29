"""Two Compliance officers, for changes that need both. TestClient signs in as the first one by default."""

from northstar_contracts.identity import HEADER, sign

SECOND = {HEADER: sign("second@northstar.test", ["Compliance"])}


def approve(client, asked):
    """Approve, as the second officer, what the first one just asked for."""
    assert asked.status_code == 202, asked.text
    change_id = asked.json()["change"]["id"]
    return client.post(f"/v1/changes/{change_id}/decide", json={"action": "approve"}, headers=SECOND)


def set_guard(client, key: str, enabled: bool) -> dict:
    asked = client.patch(f"/v1/guardrails/{key}", json={"enabled": enabled, "note": "drill"})
    done = approve(client, asked)
    assert done.status_code == 200, done.text
    return next(g for g in client.get("/v1/guardrails").json()["guardrails"] if g["key"] == key)
