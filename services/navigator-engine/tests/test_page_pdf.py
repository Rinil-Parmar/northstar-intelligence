"""T-046: an approved page as a PDF. What it says, and when there is none."""
# ruff: noqa: F811 (fixtures shared with the memo tests)

from __future__ import annotations

import hashlib
import io

import pytest
from pypdf import PdfReader
from sqlalchemy import text
from test_credit_memos import _approve, _submitted, api, harbour, model  # noqa: F401
from test_credit_reviews import AVNI, RAJ, RIYA, _step, _who
from test_pages import _decide, _doc, _draft, _get, _save, _why
from test_pages import _submitted as _page_submitted

WILL = _who("will", "Wealth")


def _pdf(api, page_id, who=RIYA, version=1):
    return api.get(f"/v1/pages/{page_id}/pdf", params={"version": version}, headers=who)


def _read_pdf(r) -> PdfReader:
    assert r.status_code == 200, r.text
    return PdfReader(io.BytesIO(r.content))


def _words(r) -> str:
    return " ".join(" ".join(p.extract_text() for p in _read_pdf(r).pages).split())


def _approved(api, **changes) -> str:
    page_id = _page_submitted(api, **changes)
    assert _decide(api, page_id).status_code == 200
    return page_id


def _body(*nodes: dict) -> dict:
    return {"type": "doc", "content": list(nodes)}


def _p(*inline: dict | str) -> dict:
    return {"type": "paragraph", "content": [{"type": "text", "text": i} if isinstance(i, str) else i for i in inline]}


def _cell(words: str, kind="tableCell", **attrs) -> dict:
    return {"type": kind, "attrs": attrs, "content": [_p(words)]}


# --- What the file says ---


def test_an_approved_memo_says_who_wrote_it_and_who_approved_it(api):
    review_id, page_id = _submitted(api)
    assert _approve(api, page_id).status_code == 200
    r = _pdf(api, page_id)
    words = _words(r)
    page = _get(api, page_id, RIYA).json()

    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="credit-memo-northern-pine-millwork-ltd-fiscal-2025-v1.pdf"' in r.headers["content-disposition"]
    assert page["title"] in words and "Version 1" in words
    assert f"Written by {page['owner']}" in words and f"Approved by {page['decided_by']}" in words
    assert "Renew the line." in words and "The owners add equity." in words
    assert "It makes window frames in Sudbury." in words
    assert "does not approve the loan" in words and review_id in words
    for doc in page["doc_ids"]:
        assert doc in words
    assert "Page 1 of" in words
    assert "changed after" not in words and "newer version" not in words


def test_the_file_can_be_read_by_a_screen_reader(api):
    pdf = _read_pdf(_pdf(api, _approved(api)))
    assert pdf.trailer["/Root"]["/MarkInfo"]["/Marked"].value
    assert pdf.metadata.title == "Loan limits"
    assert pdf.trailer["/Root"]["/Lang"].startswith("en")
    assert "<pdfuaid:part>1<" in pdf.trailer["/Root"]["/Metadata"].get_data().decode()


def test_every_kind_of_block_is_in_it(api):
    source = {"type": "source", "attrs": {"doc_id": "risk-doc", "passage": 4}}
    body = _body(
        {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Deep first"}]},
        {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Top later"}]},
        _p({"type": "text", "text": "Bold", "marks": [{"type": m} for m in ("bold", "italic", "strike")]}, source),
        _p("Line one", {"type": "hardBreak"}, "line two"),
        _p({"type": "text", "text": "a link", "marks": [{"type": "link", "attrs": {"href": "https://example.com"}}]}),
        {"type": "paragraph"},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [_p("bullet")]}]},
        {"type": "orderedList", "attrs": {"start": 7}, "content": [{"type": "listItem", "content": [_p("seventh")]}]},
        {"type": "blockquote", "content": [_p("quoted")]},
        {"type": "horizontalRule"},
        {
            "type": "table",
            "content": [
                {"type": "tableRow", "content": [_cell("Item", "tableHeader"), _cell("Value", "tableHeader")]},
                {"type": "tableRow", "content": [_cell("Tall", rowspan=9), _cell("1,250")]},
                {"type": "tableRow", "content": [_cell("(300)")]},
                {"type": "tableRow", "content": [_cell("Wide", colspan=3)]},
            ],
        },
        _p("Again", source),
    )  # fmt: skip
    r = _pdf(api, _approved(api, body=body))
    words = _words(r)
    for part in ("Deep first", "Top later", "Bold", "Line one", "line two", "a link", "bullet", "7.", "seventh",
                 "quoted", "Item", "1,250", "(300)", "Wide", "Again"):  # fmt: skip
        assert part in words, part
    # Every source number has its own line, numbered as on the screen. Passages count from 1 there too.
    assert words.count("risk-doc, passage 5") == 2
    links = [a.get_object()["/A"].get("/URI") for p in _read_pdf(r).pages for a in p.get("/Annots", [])
             if "/A" in a.get_object()]  # fmt: skip
    assert "https://example.com" in links


def test_text_that_looks_like_code_is_only_text(api):
    sneaky = '#read("/etc/passwd") $x$ *bold* = Title #include "page.json" \\ @ref <label> // gone "quotes"'
    words = _words(_pdf(api, _approved(api, title=sneaky, body=_doc(sneaky))))
    assert words.count(sneaky) >= 2


def test_french_and_mathematical_letters_are_kept(api):
    said = "Prêt accordé à l'été: levier ≤ 4,50, dépôt de 1 000 €, œuvre, −12 %"
    assert said in _words(_pdf(api, _approved(api, body=_doc(said))))


def test_a_letter_the_font_does_not_have_is_named_and_never_dropped(api):
    r = _pdf(api, _approved(api, body=_doc("All good 😀")))
    assert r.status_code == 422 and "😀" in _why(r) and "new version" in _why(r)


# --- When there is none ---


def test_only_an_approved_version_has_a_pdf(api):
    draft = _draft(api)
    r = _pdf(api, draft)
    assert r.status_code == 409 and "approved" in _why(r)
    waiting = _page_submitted(api)
    assert _pdf(api, waiting).status_code == 409
    assert _pdf(api, waiting, RAJ).status_code == 409


def test_a_page_someone_cannot_open_has_no_pdf_for_them(api):
    page_id = _approved(api)
    assert _pdf(api, page_id, WILL).status_code == 404
    assert _pdf(api, page_id, version=2).status_code == 404
    assert api.get(f"/v1/pages/{page_id}/pdf", headers=RIYA).status_code == 422  # say which version


def test_a_page_changed_in_the_database_has_no_pdf(api, session_factory):
    page_id = _approved(api)
    with session_factory() as s:
        s.execute(text("update nav_page_version set title = 'Something else'"))
        s.commit()
    r = _pdf(api, page_id)
    assert r.status_code == 409 and "does not match" in _why(r)


# --- What changed since ---


def test_an_older_version_says_that_there_is_a_newer_one(api):
    page_id = _approved(api)
    api.post(f"/v1/pages/{page_id}/new-version", headers=RIYA)
    assert "newer version" not in _words(_pdf(api, page_id))  # it is only a draft
    assert _pdf(api, page_id, version=2).status_code == 409
    assert _save(api, page_id, title="Loan limits 2").status_code == 200
    api.post(f"/v1/pages/{page_id}/submit", json={"revision": 2}, headers=RIYA)
    assert _decide(api, page_id, version=2).status_code == 200
    assert "A newer version of this page, version 2, is approved." in _words(_pdf(api, page_id))
    assert "newer version" not in _words(_pdf(api, page_id, version=2))


def test_a_memo_says_when_its_figures_changed_after_the_approval(api):
    review_id, page_id = _submitted(api)
    _approve(api, page_id)
    _step(api, review_id, "reopen", note="Late change")
    assert "The credit review was changed after this memo was approved." in _words(_pdf(api, page_id))


# --- The record ---


def test_each_download_is_on_the_sealed_log_with_the_files_fingerprint(api, session_factory):
    page_id = _approved(api)
    r = _pdf(api, page_id, RAJ)
    with session_factory() as s:
        rows = s.execute(text("select actor, note, content_hash from nav_page_log where event = 'downloaded'")).all()
        signed = s.scalar(text("select content_hash from nav_page_log where event = 'approved'"))
    assert [(x.actor, x.content_hash) for x in rows] == [("raj@northstar.test", signed)]
    assert hashlib.sha256(r.content).hexdigest() in rows[0].note
    assert signed in _words(r).replace(" ", "")  # the file names the text that was approved
    assert "Downloaded by raj@northstar.test" in _words(r)
    assert api.get("/v1/pages/log/verify", headers=AVNI).json()["intact"]
    # The page's own history is about its text, so a popular page is not buried in downloads.
    assert "downloaded" not in [e["event"] for e in _get(api, page_id, RIYA).json()["history"]]


def test_a_refused_download_leaves_no_record(api, session_factory):
    _pdf(api, _draft(api))
    with session_factory() as s:
        assert s.scalar(text("select count(*) from nav_page_log where event = 'downloaded'")) == 0


@pytest.mark.parametrize("title", ["../../etc/passwd", 'a"b\r\nx: y', "Prêt été", "???"])
def test_the_file_name_is_safe(api, title):
    r = _pdf(api, _approved(api, title=title))
    name = r.headers["content-disposition"].split("filename=")[1]
    assert name.strip('"').replace("-", "").replace(".pdf", "").isalnum() and name.isascii()
