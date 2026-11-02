"""Rule-based decision: is this tender real software development work?

Plain function on purpose — an optional LLM step can later wrap `classify`
for the "provjeri" cases without touching callers.
"""

import re
from dataclasses import dataclass, field

LABEL_CHECK = "provjeri"
LABEL_INCUMBENT = "održavanje postojećeg sustava — vjerojatno ga može dobiti samo dosadašnji dobavljač"

# computers/office equipment, telecom equipment; inside 48: servers, public-address systems, security packages
NEVER_CPV = ("30", "32", "4882", "4895", "4873")
EXCLUDED_IT_CPV = ("7231", "72224", "72411", "72412", "72415", "72417", "72253", "727", "728", "729")
STRONG_DEV_CPV = ("7220", "7221", "7223", "7224", "7225", "7226", "72413")

# Stems; a tuple means all parts must appear.
SOFTWARE_STEMS = [
    "aplikacij", "platform", "portal", ("mrežn", "stranic"), "web", "chatbot",
    ("umjetn", "inteligencij"), " ai ", "programsk", "softver", ("informacijsk", "sustav"),
]
ACTION_STEMS = [
    "izrad", "razvoj", "nadogradnj", "unaprjeđ", "unapređ", "implementacij",
    "uspostav", "prilagodb", "migracij",
]
AI_STEMS = ["chatbot", ("umjetn", "inteligencij"), " ai "]
DEV_STEMS = SOFTWARE_STEMS + ACTION_STEMS
# Outside IT CPVs only clearly-software words count ("platforma" may be a lift, "web" a heater brand).
NON_IT_SOFTWARE_STEMS = [
    "aplikacij", "portal", ("mrežn", "stranic"), " web ", "softver", ("programsk", "sustav"),
    ("programsk", "rješenj"), ("informacijsk", "sustav"),
] + AI_STEMS
# Projects the team likes most — starred in the message, never used for filtering.
FAVOURITE_STEMS = AI_STEMS + ["asistent", "agent", "chatbot", "llm", ("jezičn", "model"), ("strojn", "učenj")]
NON_IT_EXCLUDE_STEMS = ["oprem", "paket"]
MAINTENANCE_STEMS = ["održavanj", "podršk"]
LICENCE_STEMS = ["licenc", "pretplat", "produljenj", "najam", "najm"]
EXCLUDE_STEMS = ["helpdesk", "penetracijsk", "vatrozid", " edr ", "phishing", "pishing",
                 ("sigurnosn", "operativn"),
                 # Owner wants software only and no mega-systems.
                 ("video", "nadzor"), "videonadzor", "hardver", " erp ", ("planiranj", "resurs")]
EXCLUDE_UNLESS_DEV = ["hosting", "savjetovanj"]
# Not development on their own, but "Izrada aplikacije za skeniranje računa" is.
EXCLUDE_UNLESS_ACTION = ["sigurnosn", "unos podataka", "skenir", ("digitalizacij", "arhiv"),
                         "revizij", "audit", "kibernet"]


@dataclass
class Verdict:
    send: bool
    labels: list[str] = field(default_factory=list)
    favourite: bool = False


def _has(text: str, stems) -> bool:
    for stem in stems:
        parts = stem if isinstance(stem, tuple) else (stem,)
        if all(p in text for p in parts):
            return True
    return False


def classify(name: str, cpv: str) -> Verdict:
    text = " " + re.sub(r"[^\w]+", " ", name.lower()) + " "
    dev = _has(text, DEV_STEMS)

    if cpv.startswith(NEVER_CPV) or cpv.startswith(EXCLUDED_IT_CPV):
        return Verdict(False)
    if _has(text, EXCLUDE_STEMS) or (not dev and _has(text, EXCLUDE_UNLESS_DEV)):
        return Verdict(False)
    action = _has(text, ACTION_STEMS)
    if not action and _has(text, EXCLUDE_UNLESS_ACTION):
        return Verdict(False)
    # Buying/renting licences or subscriptions is not development work.
    if _has(text, LICENCE_STEMS) and not action and not _has(text, AI_STEMS):
        return Verdict(False)

    maintenance = _has(text, MAINTENANCE_STEMS)
    if cpv.startswith(STRONG_DEV_CPV):
        verdict = Verdict(True)
    elif cpv.startswith("72"):
        verdict = Verdict(True, [] if dev or maintenance else [LABEL_CHECK])
    elif cpv.startswith("48"):
        verdict = Verdict(True, [] if dev else [LABEL_CHECK])
    elif _has(text, NON_IT_SOFTWARE_STEMS) and not _has(text, NON_IT_EXCLUDE_STEMS):
        verdict = Verdict(True, [LABEL_CHECK])
    else:
        return Verdict(False)

    if maintenance and not dev:
        verdict.labels.append(LABEL_INCUMBENT)
    verdict.favourite = _has(text, FAVOURITE_STEMS)
    return verdict
