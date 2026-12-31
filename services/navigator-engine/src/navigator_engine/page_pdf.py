"""An approved page as a PDF.

The layout is in page.typ. The page goes in as data and is never part of the layout's code, so nothing that
someone types into a page can run. Typst refuses to write a file that breaks the accessibility rules it checks
(PDF/UA-1), and one with a letter it cannot draw.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import typst

from .access import Refused

Node = dict[str, Any]

_LAYOUT = Path(__file__).with_name("page.typ").read_bytes()
_NUMBER = re.compile(r"[-\u2212+(]?\$?\d[\d,. ]*[%x)]*")
_NO_FONT = re.compile(r"the text `\"(.+?)\"` could not be displayed")


def _levels(node: Node) -> set[int]:
    if node["type"] == "heading":
        return {node.get("attrs", {}).get("level", 1)}
    return set().union(*(_levels(c) for c in node.get("content", [])))


class _Layout:
    """Turns the editor's tree into what page.typ draws: headings without gaps, tables with a place for each
    cell, and source numbers counted as on the screen."""

    def __init__(self, body: Node) -> None:
        self.sources: list[dict[str, Any]] = []
        self._level = {used: i for i, used in enumerate(sorted(_levels(body)), start=1)}
        self._above = 0
        self.blocks = self._all(body)

    def _all(self, node: Node) -> list[Node]:
        return [self._node(c) for c in node.get("content", [])]

    def _node(self, node: Node) -> Node:
        kind, attrs = node["type"], node.get("attrs", {})
        if kind == "text":
            marks = {m["type"]: m.get("attrs", {}).get("href", True) for m in node.get("marks", [])}
            return {"type": kind, "text": node["text"], "marks": marks}
        if kind == "source":
            self.sources.append({"doc": attrs["doc_id"], "passage": attrs["passage"] + 1})
            return {"type": kind, "number": len(self.sources)}
        if kind == "heading":
            # A screen reader walks the headings as a tree, so no level may be skipped.
            self._above = min(self._level[attrs.get("level", 1)], self._above + 1)
            return {"type": kind, "level": self._above, "content": self._all(node)}
        if kind == "table":
            return self._table(node)
        return {"type": kind, "start": attrs.get("start", 1), "content": self._all(node)}

    def _table(self, table: Node) -> Node:
        rows = [row.get("content", []) for row in table.get("content", [])]
        taken: set[tuple[int, int]] = set()
        cells = []
        for y, row in enumerate(rows):
            x = 0
            for cell in row:
                while (x, y) in taken:
                    x += 1
                attrs = cell.get("attrs", {})
                wide, tall = attrs.get("colspan", 1), min(attrs.get("rowspan", 1), len(rows) - y)
                taken |= {(x + i, y + j) for i in range(wide) for j in range(tall)}
                content = self._all(cell)
                cells.append(
                    {
                        "x": x, "y": y, "wide": wide, "tall": tall, "content": content,
                        "head": cell["type"] == "tableHeader", "number": _is_number(content),
                    }
                )  # fmt: skip
        first = [c for c in cells if c["y"] == 0]
        titled = bool(first) and all(c["head"] and c["tall"] == 1 for c in first) and len(rows) > 1
        columns = max((x + 1 for x, _ in taken), default=0)
        return {"type": "table", "columns": columns, "titled": titled, "cells": cells}


def _is_number(blocks: list[Node]) -> bool:
    texts = [t for b in blocks for t in b.get("content", []) if t["type"] == "text"]
    return bool(_NUMBER.fullmatch("".join(t["text"] for t in texts).strip()))


def _time(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _facts(page: dict[str, Any], fingerprint: str, reader: str, now: datetime) -> list[str]:
    facts = [
        f"Version {page['version']}. Written by {page['owner']}.",
        f"Approved by {page['decided_by']} on {_time(page['decided_at'])}.",
    ]
    if page["memo"]:
        facts.append(
            f"First drafted by the AI from credit review {page['memo']['review_id']}. Approving this memo does not "
            "approve the loan."
        )
    return facts + [
        f"Downloaded by {reader} on {_time(now.isoformat())}. It is right as of then.",
        f"Fingerprint of the approved text: {fingerprint}",
    ]


def _warnings(page: dict[str, Any]) -> list[str]:
    out = []
    newer = [v["number"] for v in page["versions"] if v["status"] == "approved" and v["number"] > page["version"]]
    if newer:
        out.append(f"A newer version of this page, version {max(newer)}, is approved.")
    if page["memo"] and not page["memo"]["current"]:
        out.append("The credit review was changed after this memo was approved. The figures here may be old.")
    return out


def file_name(page: dict[str, Any]) -> str:
    plain = unicodedata.normalize("NFKD", page["title"]).encode("ascii", "ignore").decode().lower()
    return f"{re.sub(r'[^a-z0-9]+', '-', plain).strip('-')[:80].strip('-') or 'page'}-v{page['version']}.pdf"


def make_pdf(page: dict[str, Any], fingerprint: str, reader: str) -> bytes:
    """`page` is an approved page as page_store.get_page returns it, and `fingerprint` the hash of its text."""
    now = datetime.now(UTC).replace(microsecond=0)  # Typst takes whole seconds
    layout = _Layout(page["body"])
    data = {
        "title": page["title"],
        "facts": _facts(page, fingerprint, reader, now),
        "warnings": _warnings(page),
        "blocks": layout.blocks,
        "sources": layout.sources,
        "documents": page["doc_ids"],
        "footer": f"Version {page['version']}, approved {_time(page['decided_at'])[:10]}, {fingerprint[:12]}",
    }
    try:
        # Only the fonts inside the package, so the file is the same on every machine.
        return typst.compile(
            {"main": _LAYOUT, "page.json": json.dumps(data).encode()},
            ignore_system_fonts=True,
            pdf_standards=["ua-1"],
            timestamp=now,
        )
    except typst.TypstError as e:
        if letter := _NO_FONT.search(str(e)):
            shown = letter[1].encode().decode("unicode_escape") if letter[1].isascii() else letter[1]
            why = f"The PDF has no letters for \"{shown}\". Write a new version without it, or print the page."
            raise Refused(422, why) from e
        raise
