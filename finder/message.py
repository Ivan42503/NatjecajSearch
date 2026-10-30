"""Croatian Telegram (HTML parse mode) messages."""

from datetime import datetime
from html import escape

from finder.classify import Verdict
from finder.models import Tender
from finder.notice import NoticeDetails
from finder.pricing import PriceSuggestion

TELEGRAM_LIMIT = 4096
LARGE_VALUE = 300_000
HEADERS = {
    "tender": "🔔 <b>Novi IT natječaj</b>",
    "consultation": "📣 <b>Rana najava — prethodno savjetovanje</b>",
    "pin": "📣 <b>Rana najava — prethodna informacijska obavijest</b>",
}


def euro(value: float) -> str:
    return f"{round(value):,}".replace(",", ".") + " €"


def _deadline_line(t: Tender, now: datetime) -> str | None:
    if t.kind == "pin":
        return None
    label = "Rok za primjedbe" if t.kind == "consultation" else "Rok za ponude"
    if t.deadline is None:
        return f"{label}: nije naveden"
    when = t.deadline.strftime("%d.%m.%Y.")
    if t.deadline.hour or t.deadline.minute:
        when += t.deadline.strftime(" %H:%M")
    days = (t.deadline.date() - now.date()).days
    return f"{label}: {when} (još {days} dana)"


def _price_lines(t: Tender, p: PriceSuggestion | None) -> list[str]:
    if t.estimated_value is None:
        return []
    if p is None:
        return ["💶 Prijedlog cijene: premalo podataka o sličnim poslovima."]
    pct = lambda x: round(x * 100)
    return [
        f"💶 <b>Prijedlog cijene: ~{euro(p.amount)}</b>",
        f"Slični poslovi ({escape(p.group_desc)}, n={p.n}) dobiveni su za {pct(p.median)} % procjene "
        f"(raspon {pct(p.p25)}–{pct(p.p75)} %).",
        f"Ispod {pct(p.p25)} % raste rizik da naručitelj ponudu proglasi izuzetno niskom.",
        "Cijena se temelji samo na tržištu — provjerite pokriva li vaš trošak.",
    ]


def _build(t: Tender, v: Verdict, d: NoticeDetails | None, p: PriceSuggestion | None, now: datetime,
           early_link_url: str | None, description: str | None, conditions: list[str]) -> str:
    lines = [HEADERS[t.kind], f"<b>{escape(t.name)}</b>"]
    lines += [f"⚠️ {escape(label)}" for label in v.labels]
    if t.estimated_value and t.estimated_value > LARGE_VALUE:
        lines.append("⚠️ veliki projekt — provjeri promet i reference")
    lines.append(f"Naručitelj: {escape(t.contracting_body)}")
    value = f"{euro(t.estimated_value)} bez PDV-a" if t.estimated_value else "nije navedena"
    lines.append(f"Procijenjena vrijednost: {value}")
    deadline = _deadline_line(t, now)
    if deadline:
        lines.append(deadline)
    procedure = escape(t.procedure)
    if d and d.criterion:
        procedure += f"; kriterij: {escape(d.criterion)}"
    if procedure:
        lines.append(f"Postupak: {procedure}")
    if description:
        lines.append(f"Što traže: {escape(description)}")
    if conditions:
        lines.append("Uvjeti: " + " ".join(f"• {escape(c)}" for c in conditions))
    lines += _price_lines(t, p)
    if early_link_url:
        lines.append(f"Najavljeno ranije savjetovanjem: {escape(early_link_url)}")
    lines.append(f"🔗 {t.url}")
    return "\n".join(lines)


def format_tender(t: Tender, v: Verdict, d: NoticeDetails | None, p: PriceSuggestion | None,
                  now: datetime, early_link_url: str | None = None) -> str:
    description = d.description if d else None
    conditions = [c for c in ([d.guarantee, d.duration] + d.requirements if d else []) if c]
    msg = _build(t, v, d, p, now, early_link_url, description, conditions)
    # Too long: shorten the free text first, then drop it, then drop conditions.
    while len(msg) > TELEGRAM_LIMIT and description:
        description = description[: len(description) // 2].rstrip() + "…" if len(description) > 50 else None
        msg = _build(t, v, d, p, now, early_link_url, description, conditions)
    if len(msg) > TELEGRAM_LIMIT:
        msg = _build(t, v, d, p, now, early_link_url, None, [])
    return msg[:TELEGRAM_LIMIT]


def format_change(name: str, url: str, description: str) -> str:
    return "\n".join([
        "✏️ <b>Izmjena natječaja</b>",
        f"<b>{escape(name)}</b>",
        escape(description) if description else "Naručitelj je objavio izmjenu.",
        f"🔗 {escape(url)}",
    ])[:TELEGRAM_LIMIT]


def format_alert(error: str) -> str:
    return ("🚨 <b>FinderNatječaj ne radi</b>\n"
            "Dohvat s EOJN-a nije uspio — možda se stranica promijenila. "
            "Sljedeća upozorenja stižu tek kad proradi i ponovno padne.\n"
            f"Greška: {escape(error[:500])}")
