"""The real embedding client: recent questions are not sent out twice, and documents always are (T-042)."""

from __future__ import annotations

import json

import httpx
import pytest

from harbour_data import embeddings
from harbour_data.embeddings import LiteLLMEmbeddingClient


@pytest.fixture()
def wire():
    sent: list[list[str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        sent.append(texts)
        if "broken" in texts:
            return httpx.Response(500)
        return httpx.Response(200, json={"data": [{"embedding": [float(len(t))]} for t in texts]})

    return LiteLLMEmbeddingClient("http://proxy", transport=httpx.MockTransport(answer)), sent


def test_a_repeated_question_is_sent_once(wire):
    client, sent = wire
    assert client.embed(["wire limit"]) == client.embed(["wire limit"]) == [[10.0]]
    assert client.embed(["wire limits"]) == [[11.0]]
    assert sent == [["wire limit"], ["wire limits"]]
    assert "wire limit" not in client._recent  # only a hash of it is kept


def test_document_pieces_are_not_kept(wire):
    client, sent = wire
    client.embed(["a", "bb", "ccc"])
    client.embed(["a", "bb", "ccc"])
    assert len(sent) == 2 and not client._recent


def test_a_follow_up_sends_only_the_text_that_is_new(wire):
    client, sent = wire
    client.embed(["a"])
    assert client.embed(["bb", "a"]) == [[2.0], [1.0]]
    assert client.embed(["bb", "bb"]) == [[2.0], [2.0]]
    assert sent == [["a"], ["bb"]]


def test_a_failure_is_not_remembered(wire):
    client, sent = wire
    for _ in range(2):
        with pytest.raises(httpx.HTTPStatusError):
            client.embed(["broken"])
    assert len(sent) == 2


def test_only_the_most_recent_are_kept(wire, monkeypatch):
    client, sent = wire
    monkeypatch.setattr(embeddings, "_REMEMBERED", 2)
    for text in ("a", "b", "a", "c", "a", "b"):  # c pushes out b, because a was used since
        client.embed([text])
    assert sent == [["a"], ["b"], ["c"], ["b"]]
