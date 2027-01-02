"""What we know about each model and agent, in the words OSFI Guideline E-23 (Appendix 1) asks for.

This lives in code, so changing it goes through a pull request. Change the version of an agent whenever its
instructions, its model or its checks change. A sign-off covers one exact description (see fingerprint), so any
change here makes the old sign-off outdated and the agent has to be reviewed again.

Leave out what we do not know. The evidence file lists it as a gap, which is better than a guess.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date

from .router import ANSWERS_MODEL, DOCUMENTS_MODEL

_TEAM = "NorthStar platform team"
_OUR_AGENT = "Built by us, on a vendor's model"
_VENDOR_LIMITS = (
    "The vendor trained it on data we cannot see, so we can only test what comes out.",
    "We call it by its general name, so the vendor can change it without telling us.",
)
_AGENT_LIMITS = ("It can be wrong and sound sure, so a person checks its sources.",)


@dataclass(frozen=True)
class Card:
    developer: str
    origin: str
    version: str | None
    depends_on: tuple[str, ...]
    data_sources: str
    approved_uses: str
    limitations: tuple[str, ...]
    live_since: date | None = None  # when real clients or staff first relied on it
    retired_on: date | None = None  # we stopped using it by this day


def _shut_down(model: str) -> Card:
    return Card(
        developer="OpenAI",
        origin="Vendor",
        version=None,
        depends_on=("LiteLLM proxy", "OpenAI API"),
        data_sources="The vendor's own training data.",
        approved_uses=f"None. We replaced {model} in T-048, before OpenAI shut it down.",
        limitations=_VENDOR_LIMITS,
        retired_on=date(2027, 1, 14),
    )


CARDS: dict[str, Card] = {
    "gpt-6-luna": Card(
        developer="OpenAI",
        origin="Vendor",
        version=None,
        depends_on=("LiteLLM proxy", "OpenAI API"),
        data_sources="The vendor's own training data. We send it questions and passages with private data masked.",
        approved_uses="Only through Lighthouse, for the agents listed here and for the AI check on reworded attacks.",
        limitations=_VENDOR_LIMITS,
    ),
    "gpt-6.1-terra": Card(
        developer="OpenAI",
        origin="Vendor",
        version=None,
        depends_on=("LiteLLM proxy", "OpenAI API"),
        data_sources="The vendor's own training data. We send it questions and passages with private data masked.",
        approved_uses="Only through Lighthouse, for a job where our tests show that the cheap model is not enough.",
        limitations=_VENDOR_LIMITS,
    ),
    "gpt-4o": _shut_down("gpt-4o"),
    "gpt-4o-mini": _shut_down("gpt-4o-mini"),
    "text-embedding-3-small": Card(
        developer="OpenAI",
        origin="Vendor",
        version=None,
        depends_on=("LiteLLM proxy", "OpenAI API"),
        data_sources="The vendor's own training data. We send it document passages and searches, private data masked.",
        approved_uses="Finding passages in Harbour. It writes nothing and decides nothing.",
        limitations=(
            *_VENDOR_LIMITS,
            "Harbour calls it directly, so its use is not in the activity log and it has no stop switch.",
        ),
    ),
    "policy-expense": Card(
        developer=_TEAM,
        origin=_OUR_AGENT,
        version="3",
        depends_on=(ANSWERS_MODEL, "text-embedding-3-small"),
        data_sources="Bank policies in Harbour that the user may read.",
        approved_uses="Checking an expense or a policy question. A person decides unless the policy clearly allows it.",
        limitations=(*_AGENT_LIMITS, "It only knows the policies that were uploaded."),
    ),
    "credit-risk": Card(
        developer=_TEAM,
        origin=_OUR_AGENT,
        version="3",
        depends_on=(ANSWERS_MODEL, "text-embedding-3-small"),
        data_sources="Risk policies in Harbour that the user may read, and what the user types about the case.",
        approved_uses="A first view of a lending case. A person decides unless it clearly meets the policy.",
        limitations=(*_AGENT_LIMITS, "It does not check what the user typed about the borrower."),
    ),
    "credit-review": Card(
        developer=_TEAM,
        origin=_OUR_AGENT,
        version="3",
        depends_on=(DOCUMENTS_MODEL,),
        data_sources="The borrower's statements and loan agreement in Harbour, chosen by the reviewer.",
        approved_uses="Copying figures and limits for a person to confirm, and suggesting questions for the borrower "
        "from a confirmed review. Code works out the ratios.",
        limitations=(
            "The checks prove a number is in the document, not that it is on the right line.",
            "It was tested on short borrowers we made up, so real statements will score lower.",
            "A suggested question can miss what matters, so the lender still decides what to ask.",
        ),
    ),
    "credit-memo": Card(
        developer=_TEAM,
        origin=_OUR_AGENT,
        version="3",
        depends_on=(DOCUMENTS_MODEL, "credit-review"),
        data_sources="A confirmed credit review, and up to five more documents the author picks.",
        approved_uses="A first draft. A person writes the recommendation and a second person approves.",
        limitations=(
            "The checks prove a number is in the source, not that the sentence says the right thing about it.",
            "It was tested on borrowers we made up, and the judge was the same model that writes.",
        ),
    ),
    "notebook-assistant": Card(
        developer=_TEAM,
        origin=_OUR_AGENT,
        version="2",
        depends_on=(ANSWERS_MODEL, "text-embedding-3-small"),
        data_sources="Documents in Harbour that the user may read.",
        approved_uses="Answering staff questions with sources. It decides nothing.",
        limitations=(*_AGENT_LIMITS, "It only knows the documents that were uploaded."),
    ),
}


def fingerprint(card: Card | None, *governance: object) -> str:
    """Stands for one exact description: the card, plus the owner, purpose and risk tier from the registry."""
    body = json.dumps([asdict(card) if card else None, *governance], sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()
