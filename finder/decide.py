"""Should a tender be sent, and with which difficulty / urgency? Rules plus the optional Claude assessment."""

from dataclasses import dataclass
from datetime import datetime

from finder.assess import Assessment
from finder.classify import Verdict
from finder.models import Tender

VALUE_CAP = 100_000  # the team is small; bigger tenders only if AI or clearly worth it
FIT_MIN = 6
URGENT_DAYS = 7
EASY_MAX = 30_000


@dataclass
class Decision:
    send: bool
    urgent: bool
    difficulty: str | None
    fit: int | None
    briefing: str | None
    title: str | None  # None when it adds nothing to the official name
    group: str | None
    value: float | None


def needs_assessment(t: Tender, v: Verdict) -> bool:
    return v.send and t.kind == "tender"


def _rule_difficulty(t: Tender) -> str | None:
    if t.estimated_value is None:
        return None
    if t.estimated_value > VALUE_CAP or "grup" in t.name.lower():
        return "Teško"
    return "Lako" if t.estimated_value <= EASY_MAX else "Srednje"


def decide(t: Tender, v: Verdict, a: Assessment | None, now: datetime) -> Decision:
    value = a.group_value if a and a.group_value else t.estimated_value
    urgent = t.deadline is not None and (t.deadline.date() - now.date()).days <= URGENT_DAYS

    if not v.send:
        send = False
    elif v.favourite:
        send = True
    elif a is None:
        send = value is None or value <= VALUE_CAP
    else:
        send = a.fit >= FIT_MIN and (value is None or value <= VALUE_CAP or a.worth_big)

    if a is None:
        return Decision(send, urgent, _rule_difficulty(t), None, None, None, None, value)
    title = a.title if a.title and a.title.strip().lower() != t.name.strip().lower() else None
    return Decision(send, urgent, a.difficulty, a.fit, a.briefing or None, title, a.group_name or None, value)
