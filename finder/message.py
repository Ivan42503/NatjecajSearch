"""Croatian Telegram (HTML parse mode) messages — short enough to read in a few seconds."""

from datetime import datetime
from html import escape

from finder.classify import Verdict
from finder.models import Tender
from finder.notice import NoticeDetails
from finder.pricing import PriceSuggestion

LARGE_VALUE = 300_000
CHANGE_TEXT_LIMIT = 150
SUMMARY_LIMIT = 600
HEADERS = {"tender": None, "consultation": "RANA NAJAVA · prethodno savjetovanje", "pin": "RANA NAJAVA"}
FAVOURITE = "⭐ AI PROJEKT"


def euro(value: float) -> str:
    return f"{round(value):,}".replace(",", ".") + " €"


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _link(url: str) -> str:
    return f'<a href="{escape(url)}">Otvori na EOJN →</a>'


def _days_left(deadline: datetime, now: datetime) -> str:
    days = (deadline.date() - now.date()).days
    if days == 0:
        return "danas"
    word = "dan" if days % 10 == 1 and days % 100 != 11 else "dana"
    return f"još {days} {word}"


def _header(t: Tender, v: Verdict) -> str | None:
    if not v.favourite:
        return HEADERS[t.kind]
    return FAVOURITE if t.kind == "tender" else f"{FAVOURITE} · RANA NAJAVA"


def _facts(t: Tender, p: PriceSuggestion | None, now: datetime) -> list[str]:
    facts = [f"Naručitelj: {escape(t.contracting_body)}"]
    if t.estimated_value:
        facts.append(f"Vrijednost: {euro(t.estimated_value)}")
    if t.kind == "tender":
        when = f"{t.deadline:%d.%m.%Y.} ({_days_left(t.deadline, now)})" if t.deadline else "nije naveden"
        facts.append(f"Rok: {when}")
    elif t.kind == "consultation" and t.deadline:
        facts.append(f"Primjedbe do: {t.deadline:%d.%m.%Y.}")
    if p is not None and t.estimated_value:
        facts.append(f"Ponuda: ~{euro(p.amount)}")
    return facts


def format_tender(t: Tender, v: Verdict, d: NoticeDetails | None, p: PriceSuggestion | None,
                  now: datetime, early_link_url: str | None = None, summary: str | None = None) -> str:
    header = _header(t, v)
    title = f"<b>{escape(t.name)}</b>"
    lines = [f"{header}\n{title}" if header else title, ""]
    lines += _facts(t, p, now)
    notes = [escape(label) for label in v.labels]
    if t.estimated_value and t.estimated_value > LARGE_VALUE:
        notes.append("veliki projekt")
    if notes:
        lines.append("Napomena: " + " · ".join(notes))
    if early_link_url:
        lines.append("Ranije najavljeno savjetovanjem.")
    if summary:
        lines += ["", f"<i>{escape(_shorten(summary, SUMMARY_LIMIT))}</i>"]
    lines += ["", _link(t.url)]
    return "\n".join(lines)


def format_change(name: str, url: str, description: str) -> str:
    text = _shorten(description or "Naručitelj je objavio izmjenu.", CHANGE_TEXT_LIMIT)
    return f"IZMJENA NATJEČAJA\n<b>{escape(name)}</b>\n\n{escape(text)}\n\n{_link(url)}"


def format_alert(error: str) -> str:
    return ("<b>FinderNatječaj ne radi</b>\n"
            "Dohvat s EOJN-a nije uspio — možda se stranica promijenila. "
            "Sljedeća upozorenja stižu tek kad proradi i ponovno padne.\n"
            f"Greška: {escape(error[:500])}")
