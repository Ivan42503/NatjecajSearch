"""Croatian Telegram (HTML parse mode) messages — short enough to read in a few seconds."""

from datetime import datetime
from html import escape

from finder.classify import Verdict
from finder.decide import Decision
from finder.models import Tender
from finder.pricing import PriceSuggestion

CHANGE_TEXT_LIMIT = 150
SUMMARY_LIMIT = 600
TITLE_LIMIT = 120  # keeps the message well under Telegram's 4096-character limit
HEADERS = {"tender": None, "consultation": "RANA NAJAVA · prethodno savjetovanje", "pin": "RANA NAJAVA"}
FAVOURITE = "⭐ AI PROJEKT"
URGENT = "⚡ HITNO"


def euro(value: float) -> str:
    return f"{round(value):,}".replace(",", ".") + " €"


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _days_left(deadline: datetime, now: datetime) -> str:
    days = (deadline.date() - now.date()).days
    if days == 0:
        return "danas"
    word = "dan" if days % 10 == 1 and days % 100 != 11 else "dana"
    return f"još {days} {word}"


def _when(deadline: datetime) -> str:
    return f"{deadline:%d.%m.%Y.}" + (f" {deadline:%H:%M}" if (deadline.hour, deadline.minute) != (0, 0) else "")


def _headers(t: Tender, v: Verdict, d: Decision | None) -> list[str]:
    lines = [URGENT] if d and d.urgent else []
    if v.favourite:
        lines.append(FAVOURITE if t.kind == "tender" else f"{FAVOURITE} · RANA NAJAVA")
    elif HEADERS[t.kind]:
        lines.append(HEADERS[t.kind])
    return lines


def _facts(t: Tender, d: Decision | None, p: PriceSuggestion | None, now: datetime) -> list[str]:
    facts = [f"🏛 {escape(t.contracting_body)}"]
    value = d.value if d else t.estimated_value
    if value:
        line = f"💰 <b>{euro(value)}</b>"
        if p is not None:
            line += f" · ponuda ~{euro(p.amount)}"
        if d and d.group:
            line += f" · {escape(d.group)}"
        facts.append(line)
    if t.kind == "tender":
        when = f"{_when(t.deadline)} ({_days_left(t.deadline, now)})" if t.deadline else None
        facts.append(f"⏰ Ponude do {when}" if when else "⏰ Rok nije naveden")
    elif t.kind == "consultation" and t.deadline:
        facts.append(f"⏰ Primjedbe do {t.deadline:%d.%m.%Y.}")
    if d and (d.difficulty or d.fit is not None):
        parts = [f"🧩 Težina: {d.difficulty}"] if d.difficulty else []
        if d.fit is not None:
            parts.append(f"🎯 {d.fit}/10")
        facts.append(" · ".join(parts))
    return facts


def format_tender(t: Tender, v: Verdict, d: Decision | None, p: PriceSuggestion | None,
                  now: datetime, early_link_url: str | None = None) -> str:
    lines = _headers(t, v, d)
    if d and d.title:
        lines += [f"<b>{escape(_shorten(d.title, TITLE_LIMIT))}</b>", f"<i>Službeni naziv: {escape(t.name)}</i>"]
    else:
        lines.append(f"<b>{escape(t.name)}</b>")
    lines.append("")
    lines += _facts(t, d, p, now)
    if v.labels:
        lines.append("⚠️ " + " · ".join(escape(label) for label in v.labels))
    if early_link_url:
        lines.append("Ranije najavljeno savjetovanjem.")
    if d and d.briefing:
        lines += ["", f"<blockquote expandable>{escape(_shorten(d.briefing, SUMMARY_LIMIT))}</blockquote>"]
    return "\n".join(lines)


def format_change(name: str, description: str) -> str:
    text = _shorten(description or "Naručitelj je objavio izmjenu.", CHANGE_TEXT_LIMIT)
    return f"IZMJENA NATJEČAJA\n<b>{escape(name)}</b>\n\n{escape(text)}"


def format_alert(error: str) -> str:
    return ("<b>FinderNatječaj ne radi</b>\n"
            "Dohvat s EOJN-a nije uspio — možda se stranica promijenila. "
            "Sljedeća upozorenja stižu tek kad proradi i ponovno padne.\n"
            f"Greška: {escape(error[:500])}")
