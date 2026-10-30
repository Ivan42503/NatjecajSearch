"""Extract the details a bidder cares about from an EOJN notice document (HTML)."""

import html
import re
from dataclasses import dataclass, field

DESCRIPTION_MAX = 400
# Section headings like "4.1.4. Opcije" — small numbers only, so dates (20.11.2026.) don't match.
HEADING = r"\s\d{1,2}(?:\.\d{1,2})+\.\s"

REQUIREMENT_PHRASES = [
    (("Popis glavnih usluga", "Popis glavnih isporuka", "Popis radova"), "reference (popis glavnih usluga)"),
    (("godišnji promet", "Godišnji promet"), "minimalni godišnji promet"),
    (("Tehnički stručnjaci",), "tehnički stručnjaci"),
    (("Obrazovne i stručne kvalifikacije",), "obrazovne i stručne kvalifikacije"),
    (("Norme za osiguranje kvalitete",), "norme osiguranja kvalitete (npr. ISO 9001)"),
    (("Norme za upravljanje okolišem",), "norme upravljanja okolišem (npr. ISO 14001)"),
]


@dataclass
class NoticeDetails:
    description: str | None
    criterion: str | None
    duration: str | None
    guarantee: str | None
    requirements: list[str] = field(default_factory=list)


def plain_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"


def _description(text: str) -> str | None:
    m = re.search(r"Opis nabave: (.*?)(?= CPV Oznaka|" + HEADING + r"|$)", text)
    return _shorten(m.group(1).strip(), DESCRIPTION_MAX) if m else None


def _criterion(text: str) -> str | None:
    m = re.search(r"Kriterij za odabir ponude ((?:Cijena|Kvaliteta|Troškovi):.*?)(?=" + HEADING + r"|$)", text)
    if not m:
        return None
    # The weight table comes first; free-text explanations start with "Naručitelj …" / "Opis kriterija …".
    table = re.split(r"\b(?:Naručitelj|Opis kriterija)\b", m.group(1))[0]
    body = re.sub(r"\b(Cijena|Kvaliteta|Troškovi):|Naziv kriterija|Značaj", " ", table)
    body = re.sub(r"\s+", " ", body).strip()
    weights = re.findall(r"(\D+?)\s(\d{1,3})(?=\s|$)", body)
    if weights:
        return ", ".join(f"{name.strip()} {value} %" for name, value in weights)
    return "najniža cijena" if body.startswith("Cijena") else None


def _duration(text: str) -> str | None:
    for m in re.finditer(r"\d\.\d\.\d\. Trajanje ugovora(.*?)(?=" + HEADING + r"|$)", text):
        content = m.group(1).strip()
        if not content:
            continue
        fixed = re.search(r"Rok završetka izvršenja je [^.]*\.", content)
        return fixed.group(0) if fixed else _shorten(content, 200)
    return None


def _guarantee(text: str) -> str | None:
    m = re.search(r"jamstvo na iznos od ([\d.,]+ EUR)", text)
    return f"Jamstvo za ozbiljnost ponude: {m.group(1)}" if m else None


def _requirements(text: str) -> list[str]:
    return [label for phrases, label in REQUIREMENT_PHRASES if any(p in text for p in phrases)]


def parse_notice_html(raw: str) -> NoticeDetails:
    text = plain_text(raw)
    return NoticeDetails(
        description=_description(text),
        criterion=_criterion(text),
        duration=_duration(text),
        guarantee=_guarantee(text),
        requirements=_requirements(text),
    )
