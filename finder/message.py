"""Croatian Telegram (HTML parse mode) messages — short enough to read in a few seconds."""

from datetime import datetime
from html import escape

from finder.classify import Verdict
from finder.models import Tender
from finder.notice import NoticeDetails
from finder.pricing import PriceSuggestion

TELEGRAM_LIMIT = 4096
LARGE_VALUE = 300_000
CHANGE_TEXT_LIMIT = 150


def euro(value: float) -> str:
    return f"{round(value):,}".replace(",", ".") + " €"


def _when(t: Tender, now: datetime) -> str:
    if t.kind == "pin":
        return "najava"
    if t.kind == "consultation":
        return f"najava · primjedbe do {t.deadline:%d.%m.}" if t.deadline else "najava"
    if t.deadline is None:
        return "rok nije naveden"
    return f"rok {t.deadline:%d.%m.} ({(t.deadline.date() - now.date()).days} dana)"


def format_tender(t: Tender, v: Verdict, d: NoticeDetails | None, p: PriceSuggestion | None,
                  now: datetime, early_link_url: str | None = None, summary: str | None = None) -> str:
    icon = "🔔" if t.kind == "tender" else "📣"
    name = escape(t.name)
    if v.favourite:
        icon = "⭐🤖" if t.kind == "tender" else "⭐📣"
        name = "AI · " + name
    info = [escape(t.contracting_body)]
    if t.estimated_value:
        info.append(euro(t.estimated_value))
    info.append(_when(t, now))
    lines = [f"{icon} <b>{name}</b>", " · ".join(info)]
    if summary:
        lines.append(f"📝 {escape(summary)}")
    if p is not None and t.estimated_value:
        lines.append(f"💶 Ponuda: ~{euro(p.amount)}")
    warnings = [escape(label) for label in v.labels]
    if t.estimated_value and t.estimated_value > LARGE_VALUE:
        warnings.append("veliki projekt")
    if warnings:
        lines.append("⚠️ " + " · ".join(warnings))
    if early_link_url:
        lines.append("📣 ranije najavljeno")
    lines.append(f"🔗 {t.url}")
    return "\n".join(lines)[:TELEGRAM_LIMIT]


def format_change(name: str, url: str, description: str) -> str:
    text = description or "Naručitelj je objavio izmjenu."
    if len(text) > CHANGE_TEXT_LIMIT:
        text = text[:CHANGE_TEXT_LIMIT].rstrip() + "…"
    return f"✏️ Izmjena: <b>{escape(name)}</b>\n{escape(text)}\n🔗 {escape(url)}"


def format_alert(error: str) -> str:
    return ("🚨 <b>FinderNatječaj ne radi</b>\n"
            "Dohvat s EOJN-a nije uspio — možda se stranica promijenila. "
            "Sljedeća upozorenja stižu tek kad proradi i ponovno padne.\n"
            f"Greška: {escape(error[:500])}")
