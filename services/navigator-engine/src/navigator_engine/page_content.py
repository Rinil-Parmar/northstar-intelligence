"""What a page may contain, and the checks made on its text.

A page is stored as the editor's document tree and never as HTML. Everything that is not on the short list
below is refused, so a page cannot carry a script, a tracking image or a javascript link to its reader.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

from northstar_contracts.pii import find_pii, strip_invisible

MAX_CHARS = 300_000  # of saved content, far more than a long policy
_MAX_DEPTH = 40

# What private data is called in a message. A name, phone or email is normal in a bank document, so those
# do not hold a page back.
_PRIVATE = {
    "CA_SIN": "a SIN",
    "CREDIT_CARD": "a card number",
    "CA_BANK_ACCOUNT": "a bank account number",
    "IBAN_CODE": "an IBAN",
}


class BadContent(ValueError):
    """The content has something in it that a page may not hold."""


def _whole(low: int, high: int) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def _widths(v: Any) -> bool:
    return isinstance(v, list) and len(v) <= 50 and all(_whole(1, 5000)(w) for w in v)


_SAFE_LINK = re.compile(r"(?:https?://|mailto:)[^\s\x00-\x1f]+", re.IGNORECASE)

# Each kind of block with the attributes it may keep, and the check each value has to pass.
_CELL = {"colspan": _whole(1, 50), "rowspan": _whole(1, 500), "colwidth": _widths}
_NODES: dict[str, dict[str, Callable[[Any], bool]]] = {
    "doc": {},
    "paragraph": {},
    "heading": {"level": _whole(1, 3)},
    "bulletList": {},
    "orderedList": {"start": _whole(0, 100_000)},
    "listItem": {},
    "blockquote": {},
    "horizontalRule": {},
    "hardBreak": {},
    "table": {},
    "tableRow": {},
    "tableHeader": _CELL,
    "tableCell": _CELL,
    # A numbered reference to one passage of a source document. It has no text of its own.
    "source": {
        "doc_id": lambda v: isinstance(v, str) and 0 < len(v) <= 128 and "\x00" not in v,
        "passage": _whole(0, 1_000_000),
    },
}
_MARKS: dict[str, dict[str, Callable[[Any], bool]]] = {
    "bold": {},
    "italic": {},
    "strike": {},
    "link": {"href": lambda v: isinstance(v, str) and len(v) <= 2000 and bool(_SAFE_LINK.fullmatch(v))},
}

EMPTY: dict[str, Any] = {"type": "doc", "content": [{"type": "paragraph"}]}


def _attrs(given: Any, allowed: dict[str, Callable[[Any], bool]]) -> dict[str, Any]:
    given = given if isinstance(given, dict) else {}
    return {name: given[name] for name, ok in allowed.items() if ok(given.get(name))}


def _clean(node: Any, depth: int) -> dict[str, Any]:
    if depth > _MAX_DEPTH:
        raise BadContent("This page has too many lists or tables inside each other.")
    kind = node.get("type") if isinstance(node, dict) else None
    if kind == "text":
        text = node.get("text")
        text = text.replace("\x00", "") if isinstance(text, str) else ""
        if not text:
            raise BadContent("This page has text that could not be read.")
        out: dict[str, Any] = {"type": "text", "text": text}
        marks = []
        for mark in node.get("marks") or []:
            name = mark.get("type") if isinstance(mark, dict) else None
            if name not in _MARKS:
                raise BadContent("This page has formatting that is not supported.")
            attrs = _attrs(mark.get("attrs"), _MARKS[name])
            if name == "link" and not attrs:
                raise BadContent("A link has to start with https://, http:// or mailto:.")
            marks.append({"type": name, **({"attrs": attrs} if attrs else {})})
        return out | ({"marks": marks} if marks else {})
    if kind not in _NODES:
        raise BadContent("This page has something in it that is not supported, such as an image.")
    attrs = _attrs(node.get("attrs"), _NODES[kind])
    if kind == "source" and len(attrs) < 2:
        raise BadContent("This page has a source number that leads nowhere.")
    content = [_clean(child, depth + 1) for child in node.get("content") or []]
    return {"type": kind, **({"attrs": attrs} if attrs else {}), **({"content": content} if content else {})}


def clean(body: Any) -> dict[str, Any]:
    """The same document with only what a page may hold. Raises BadContent for anything else."""
    if not isinstance(body, dict) or body.get("type") != "doc":
        raise BadContent("This page could not be read.")
    out = _clean(body, 0)
    if len(json.dumps(out)) > MAX_CHARS:
        raise BadContent("This page is too long. Split it into two pages.")
    return out


def cited(node: dict[str, Any]) -> set[str]:
    """The documents its source numbers lead to."""
    if node["type"] == "source":
        return {node["attrs"]["doc_id"]}
    return set().union(*(cited(c) for c in node.get("content", [])))


_INLINE = {"text", "hardBreak", "source"}


def plain_text(node: dict[str, Any]) -> str:
    """The words, one block to a line. Text that is only split by formatting stays together, so a number with
    a few bold digits is still found."""
    if node["type"] == "text":
        return node["text"]
    if node["type"] == "hardBreak":
        return "\n"
    if node["type"] == "source":
        return ""
    children = node.get("content", [])
    inline = all(c["type"] in _INLINE for c in children)
    return ("" if inline else "\n").join(plain_text(c) for c in children)


def private_data(title: str, body: dict[str, Any]) -> list[str]:
    """The kinds of private data in the page, in words."""
    text = strip_invisible(f"{title}\n{plain_text(body)}")
    return list(dict.fromkeys(_PRIVATE[f.kind] for f in find_pii(text, _PRIVATE)))


def content_hash(title: str, body: dict[str, Any], doc_ids: list[str], team: list[str]) -> str:
    """Names exactly this text with these sources and readers, so a sign-off can be tied to it."""
    whole = json.dumps([title, body, doc_ids, team], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(whole.encode()).hexdigest()
