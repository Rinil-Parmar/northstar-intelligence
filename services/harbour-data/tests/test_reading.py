"""T-043: what a question gets to read. Roles are applied before ranking, a notebook can be limited to
chosen documents, and a match brings the text around it."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from northstar_contracts.identity import HEADER, sign

from harbour_data.api import create_app
from harbour_data.db import DocRegistry
from harbour_data.embeddings import DeterministicEmbeddingClient
from harbour_data.index import gather, index_document, search

EMBED = DeterministicEmbeddingClient()


def _sentence(topic: str, i: int) -> str:
    """Long enough that each one becomes its own passage."""
    return f"{topic} section {i} says " + " ".join(f"{topic}{i}word{n}" for n in range(45)) + "."


def _add(sf, doc_id: str, content: str, roles=("Risk",)) -> int:
    with sf() as s:
        s.add(DocRegistry(content_hash=doc_id, doc_id=doc_id, entitlements=",".join(roles)))
        s.commit()
    return index_document(sf, EMBED, doc_id=doc_id, content=content, entitlements=list(roles))


def _long(topic: str, passages: int) -> str:
    return " ".join(_sentence(topic, i) for i in range(passages))


def _gather(sf, query, **kw):
    return gather(sf, EMBED, query=query, roles=kw.pop("roles", ["Risk"]), **kw)


@pytest.mark.parametrize("mode", ["keyword", "vector", "hybrid"])
def test_documents_a_role_cannot_see_do_not_crowd_out_the_ones_it_can(session_factory, mode):
    for i in range(30):
        _add(session_factory, f"wealth-{i}", f"The wire transfer limit is {i} dollars.", ["Wealth"])
    _add(session_factory, "risk", "A note on the wire transfer limit, which clients can ask branches to review.")
    hits = search(session_factory, EMBED, query="wire transfer limit", roles=["Risk"], mode=mode)
    assert [h.doc_id for h in hits] == ["risk"]


def test_no_roles_means_no_passages(session_factory):
    _add(session_factory, "risk", "The wire transfer limit.")
    assert search(session_factory, EMBED, query="wire transfer limit", roles=[]) == []


def test_a_role_matches_whole_names_only(session_factory):
    _add(session_factory, "doc", "The wire transfer limit.", ["Internal Audit"])
    assert search(session_factory, EMBED, query="wire transfer limit", roles=["Audit"]) == []


def test_only_chosen_documents_are_read(session_factory):
    _add(session_factory, "best", "The wire transfer limit is fifty thousand dollars.")
    _add(session_factory, "chosen", _long("holiday", 4) + " The wire desk closes at five.")
    found = _gather(session_factory, "wire transfer limit", doc_ids=["chosen"], neighbours=1)
    assert {h.doc_id for h in found.hits} == {"chosen"}


def test_choosing_a_document_never_widens_a_role(session_factory):
    _add(session_factory, "open", "Branch hours.")
    _add(session_factory, "secret", "The wire transfer limit.", ["Wealth"])
    found = _gather(session_factory, "wire transfer limit", doc_ids=["open", "secret", "removed"], whole_up_to=40)
    assert [h.doc_id for h in found.hits] == ["open"]
    assert found.unavailable == ["secret", "removed"]  # a missing one and a forbidden one look the same
    assert _gather(session_factory, "wire transfer limit", doc_ids=["secret"], whole_up_to=40).hits == []


def test_a_match_brings_its_neighbours_in_reading_order(session_factory):
    assert _add(session_factory, "manual", _long("alpha", 9)) == 9
    found = _gather(session_factory, "alpha5word1 alpha5word2 alpha5word3", top_k=1, neighbours=1)
    assert [h.chunk_index for h in found.hits] == [4, 5, 6]
    assert [h.score > 0 for h in found.hits] == [False, True, False]
    assert found.documents == [("manual", 3, 9)]


def test_neighbours_stay_inside_the_document(session_factory):
    _add(session_factory, "a", _long("alpha", 2))
    _add(session_factory, "b", _long("beta", 2), ["Wealth"])
    found = _gather(session_factory, "alpha1word1 alpha1word2", top_k=1, neighbours=3)
    assert [(h.doc_id, h.chunk_index) for h in found.hits] == [("a", 0), ("a", 1)]


def test_short_chosen_documents_are_read_whole_without_embedding(session_factory):
    _add(session_factory, "one", _long("alpha", 3))
    _add(session_factory, "two", _long("beta", 2))

    class NoEmbedding:
        def embed(self, texts):
            raise AssertionError("not needed when everything is read")

    found = gather(
        session_factory, NoEmbedding(), query="anything", roles=["Risk"], doc_ids=["two", "one"], whole_up_to=5
    )
    assert [(h.doc_id, h.chunk_index) for h in found.hits] == [
        ("two", 0), ("two", 1), ("one", 0), ("one", 1), ("one", 2)
    ]  # fmt: skip
    assert found.documents == [("two", 2, 2), ("one", 3, 3)]


def test_every_chosen_document_is_represented(session_factory):
    _add(session_factory, "strong", _long("limit", 8))
    _add(session_factory, "weak", _long("other", 8) + " One limit applies.")
    query = " ".join(f"limit{i}word1" for i in range(8))
    found = _gather(session_factory, query, doc_ids=["strong", "weak"], top_k=3, whole_up_to=5)
    assert {h.doc_id for h in found.hits} == {"strong", "weak"}
    assert {d for d, _, _ in found.documents} == {"strong", "weak"}


def test_a_follow_up_finds_its_subject_and_a_new_subject_finds_its_own(session_factory):
    _add(session_factory, "meals", "The dinner expense limit is eighty dollars, and one hundred twenty for managers.")
    _add(session_factory, "wires", "The wire transfer limit is fifty thousand dollars.")
    for i in range(12):
        _add(session_factory, f"noise-{i}", f"For managers: what managers and their managers do in week {i}.")
    before = "What is the dinner expense limit?"

    def first(query, context):
        return search(session_factory, EMBED, query=query, roles=["Risk"], context=context)

    assert "meals" not in {h.doc_id for h in first("And for managers?", None)[:1]}
    assert first("And for managers?", before)[0].doc_id == "meals"
    assert "wires" in {h.doc_id for h in first("What is the wire transfer limit?", before)[:2]}


# --- the API ---


@pytest.fixture()
def client(session_factory, settings) -> TestClient:
    return TestClient(create_app(session_factory=session_factory, settings=settings, embed_client=EMBED))


def _as(*roles: str) -> dict[str, str]:
    return {HEADER: sign("reader@northstar.test", list(roles))}


def test_search_reports_what_was_read(client, session_factory):
    _add(session_factory, "manual", _long("alpha", 9))
    body = {
        "query": "alpha5word1 alpha5word2", "roles": ["Risk"], "top_k": 1, "neighbours": 1,
        "doc_ids": ["manual", "gone"], "whole_up_to": 4,
    }  # fmt: skip
    r = client.post("/search", json=body, headers=_as("Risk")).json()
    assert r["documents"] == [{"doc_id": "manual", "read": 3, "total": 9}]
    assert r["unavailable"] == ["gone"]


def test_an_empty_choice_is_refused_rather_than_read_as_everything(client):
    body = {"query": "x", "roles": ["Risk"], "doc_ids": []}
    assert client.post("/search", json=body, headers=_as("Risk")).status_code == 422


def test_documents_lists_only_what_the_caller_may_read(client, session_factory):
    _add(session_factory, "risk_policy", "One.")
    _add(session_factory, "risk-limits", "Two.", ["Risk", "Wealth"])
    _add(session_factory, "wealth_policy", "Three.", ["Wealth"])
    r = client.get("/documents", headers=_as("Risk")).json()
    assert {d["doc_id"] for d in r["documents"]} == {"risk_policy", "risk-limits"} and r["total"] == 2
    assert client.get("/documents?q=POLICY", headers=_as("Risk")).json()["documents"][0]["doc_id"] == "risk_policy"
    # "_" is a character here, not a wildcard.
    assert client.get("/documents?q=k_", headers=_as("Risk")).json()["total"] == 1
    page = client.get("/documents?limit=1", headers=_as("Risk")).json()
    assert len(page["documents"]) == 1 and page["total"] == 2
    assert client.get("/documents", headers=_as("Fraud & AML")).json() == {"documents": [], "total": 0}


def test_readable_says_which_documents_the_signed_in_user_can_open(session_factory, settings, fake_embed):
    _add(session_factory, "risk", "Wire limits.")
    _add(session_factory, "wealth", "Fee schedule.", ["Wealth"])
    api = TestClient(create_app(session_factory=session_factory, settings=settings, embed_client=fake_embed))
    asked = {"doc_ids": ["risk", "wealth", "never-was"]}
    r = api.post("/documents/readable", json=asked, headers={HEADER: sign("riya@northstar.test", ["Risk"])})
    assert r.json() == {"readable": ["risk"]}
    assert api.post("/documents/readable", json={"doc_ids": []}).json() == {"readable": []}
