"""Turns the evidence into one web page file that opens anywhere and prints cleanly.

No script and nothing loaded from outside, so it looks the same in ten years and needs no connection. Every
value goes through escape(): people typed some of it.
"""

from __future__ import annotations

from collections.abc import Iterable
from html import escape
from typing import Any

GUIDELINE = "https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027"

RESULTS = {"fit": "Fit for use", "fit_with_limits": "Fit for use, with limits", "not_fit": "Not fit for use"}
STATES = {"current": "", "outdated": "outdated", "overdue": "overdue", "altered": "does not count"}

_STYLE = """
body { font: 14px/1.5 system-ui, sans-serif; color: #0f172a; max-width: 960px; margin: 32px auto; padding: 0 20px }
h1 { font-size: 24px; margin: 0 } h2 { font-size: 18px; margin: 32px 0 8px } h3 { font-size: 15px; margin: 0 }
p { margin: 6px 0 } .soft { color: #475569 } .bad { color: #b91c1c; font-weight: 600 }
table { border-collapse: collapse; width: 100%; margin: 8px 0 }
th, td { border-bottom: 1px solid #cbd5e1; padding: 6px 8px 6px 0; text-align: left; vertical-align: top }
th { font-weight: 600; width: 190px } thead th { width: auto; border-bottom: 2px solid #0f172a }
td.n { text-align: right; font-variant-numeric: tabular-nums } td { overflow-wrap: anywhere }
.item { border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px 16px; margin: 12px 0 }
.gaps { border: 2px solid #b91c1c; border-radius: 8px; padding: 4px 16px 10px }
@media print {
  body { margin: 0; max-width: none; font-size: 11px }
  tr { break-inside: avoid } h2, h3 { break-after: avoid }
}
"""


def _e(value: Any) -> str:
    return escape(str(value))


def _time(iso: str | None) -> str:
    return f"{iso[:10]} {iso[11:16]} UTC" if iso else "not known"


def _list(values: Iterable[str]) -> str:
    return "<ul>" + "".join(f"<li>{_e(v)}</li>" for v in values) + "</ul>"


def _rows(rows: Iterable[tuple[str, str]]) -> str:
    """Pairs of a label and ready HTML."""
    return "<table>" + "".join(f"<tr><th scope='row'>{_e(k)}</th><td>{v}</td></tr>" for k, v in rows) + "</table>"


_UNKNOWN = "<span class='bad'>Not known</span>"


def _review(review: dict[str, Any] | None) -> str:
    if review is None:
        return "<span class='bad'>Nobody has signed off a review</span>"
    state = STATES[review["state"]]
    mark = f" <span class='bad'>({state})</span>" if state else ""
    return (
        f"{RESULTS[review['result']]}{mark}<br>Reviewed by {_e(review['reviewed_by'])}, approved by "
        f"{_e(review['approved_by'])}, {_time(review['at'])}<br>Next review by {_e(review['next_review'])}"
        f"<br>{_e(review['findings'])}"
    )


def _tests(tests: list[dict[str, Any]]) -> str:
    if not tests:
        return "<span class='bad'>No saved result</span>"
    out = []
    for t in tests:
        verdict = "passed" if t["passed"] else "did not pass"
        if t["altered"]:
            verdict = "does not count, it is not on the sealed log"
        style = "" if t["passed"] and not t["altered"] else " class='bad'"
        scores = "; ".join(f"{x['label']}: {x['value']}" for x in t["scores"])
        out.append(
            f"<p><b>{_e(t['name'])}</b> <span{style}>{verdict}</span>, {_time(t['at'])}<br>{_e(scores)}"
            f"<br><span class='soft'>Code {_e(t['code_version'])}</span></p>"
        )
    return "".join(out)


def _item(i: dict[str, Any]) -> str:
    use = i["use"]
    state = "<span class='bad'>Stopped</span>" if i["stopped"] else "Running"
    facts = [
        ("What it does", _e(i["purpose"])),
        ("Risk tier", f"{i['risk_tier']} (1 is the highest)"),
        ("Owner", _e(i["owner"])),
        ("Developer", _e(i["developer"]) if i["developer"] else _UNKNOWN),
        ("Origin", _e(i["origin"]) if i["origin"] else _UNKNOWN),
        ("Version", _e(i["version"]) if i["version"] else _UNKNOWN),
        ("Live since", _e(i["live_since"]) if i["live_since"] else "Not live. It runs on a test setup only."),
        ("Depends on", _e(", ".join(i["depends_on"])) if i["depends_on"] else _UNKNOWN),
        ("Data it uses", _e(i["data_sources"]) if i["data_sources"] else _UNKNOWN),
        ("Approved uses", _e(i["approved_uses"]) if i["approved_uses"] else _UNKNOWN),
        ("Known limits", _list(i["limitations"]) if i["limitations"] else _UNKNOWN),
        ("Review", _review(i["review"])),
        ("Tests", _tests(i["tests"])),
        (
            "In this period",
            f"{state}. {use['requests']:,} requests, {use['stopped']:,} of them refused, ${use['cost_usd']:.2f}. "
            + _e(i["not_counted"] or ""),
        ),
    ]
    return (
        f"<div class='item'><h3>{_e(i['name'])}</h3><p class='soft'>{_e(i['kind'].capitalize())}, {_e(i['id'])}</p>"
        f"{_rows(facts)}</div>"
    )


def _table(heads: list[str], rows: Iterable[Iterable[str]]) -> str:
    head = "".join(f"<th scope='col'>{_e(h)}</th>" for h in heads)
    body = "".join("<tr>" + "".join(rows_) + "</tr>" for rows_ in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render(e: dict[str, Any]) -> str:
    title = f"AI model risk evidence, {e['since']} to {e['until']}"
    missing = ([f"<td>{_e(g['about'])}</td>", f"<td>{_e(g['text'])}</td>"] for g in e["gaps"])
    gaps = _table(["About", "What is missing"], missing) if e["gaps"] else "<p>None found.</p>"
    retired = "".join(f"<li>{_e(r['id'])}: {_e(r['purpose'])} Owner: {_e(r['owner'])}</li>" for r in e["retired"])
    changes = (
        _table(["When", "What"], ([f"<td>{_time(c['at'])}</td>", f"<td>{_e(c['what'])}</td>"] for c in e["changes"]))
        if e["changes"]
        else "<p>Nothing was changed.</p>"
    )
    counted = ([f"<td>{_e(c['label'])}</td>", f"<td class='n'>{c['count']:,}</td>"] for c in e["counts"])
    counts = _table(["What", "How many"], counted)
    logs = _table(
        ["Log", "Records", "Result"],
        (
            [
                f"<td>{_e(x['name'])}</td>",
                f"<td class='n'>{x['records']:,}</td>",
                "<td>Intact</td>" if x["intact"] else f"<td class='bad'>Tampered with. {_e(x['problem'])}</td>",
            ]
            for x in e["logs"]
        ),
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title>
<style>{_STYLE}</style>
</head>
<body>
<h1>AI model risk evidence</h1>
<p class="soft">NorthStar Intelligence. {_e(e['since'])} to {_e(e['until'])}, whole days in UTC. Made on
{_time(e['made_at'])} by {_e(e['made_by'])}.</p>
<p>This supports <a href="{GUIDELINE}">OSFI Guideline E-23, Model Risk Management</a>. It is not a statement that we
comply with it. Models and agents are shown as they were when this file was made. Requests, changes and counts are
for the period.</p>

<h2>What is missing</h2>
<div class="gaps">{gaps}</div>

<h2>What this file does not show</h2>
{_list(e['not_shown'])}

<h2>Models and agents</h2>
{''.join(_item(i) for i in e['items'])}
{f"<p>No longer used:</p><ul>{retired}</ul>" if retired else ""}

<h2>What was changed, and by whom</h2>
<p class="soft">From the sealed log: guardrails, stops and restarts, reviews, test results and earlier evidence
files.</p>
{changes}

<h2>What people decided, and what was refused</h2>
{counts if e['counts'] else "<p>Not available.</p>"}

<h2>Are the records intact?</h2>
<p class="soft">Each record is sealed together with the one before it. This check read every record.</p>
{logs}
</body>
</html>
"""
