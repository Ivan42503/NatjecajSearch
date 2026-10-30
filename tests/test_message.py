from datetime import datetime

from finder.classify import LABEL_CHECK, Verdict
from finder.message import format_alert, format_change, format_tender
from finder.models import Tender
from finder.notice import NoticeDetails
from finder.pricing import PriceSuggestion

NOW = datetime(2026, 10, 30, 16, 0)


def umag(**kw) -> Tender:
    base = dict(kind="tender", id=110200, name="Izrada AI agenta na mrežnim stranicama Grada Umaga",
                contracting_body="GRAD UMAG", estimated_value=50000.0, cpv="72262000",
                cpv_label="72262000 - Usluge razvoja programske podrške",
                deadline=datetime(2026, 11, 15, 12, 0), procedure="Otvoreni postupak",
                published=NOW, plan_item_id=None)
    return Tender(**{**base, **kw})


DETAILS = NoticeDetails(
    description="AI agent koji čita dokumentaciju grada i odgovara građanima.",
    criterion="najniža cijena", duration="Rok završetka izvršenja je 6 mjeseci.",
    guarantee="Jamstvo za ozbiljnost ponude: 1.500,00 EUR",
    requirements=["reference (popis glavnih usluga)"],
)
PRICE = PriceSuggestion(42000, 0.84, 0.71, 0.95, 40, "CPV 722…, 30–150 tis. €")
LINK = '<a href="https://eojn.hr/tender-eo/110200">Otvori na EOJN →</a>'


def test_tender_layout():
    msg = format_tender(umag(), Verdict(True), DETAILS, PRICE, NOW)
    assert msg == ("<b>Izrada AI agenta na mrežnim stranicama Grada Umaga</b>\n\n"
                   "Naručitelj: GRAD UMAG\n"
                   "Vrijednost: 50.000 €\n"
                   "Rok: 15.11.2026. (još 16 dana)\n"
                   "Ponuda: ~42.000 €\n\n"
                   + LINK)


def test_favourite_header_and_summary():
    msg = format_tender(umag(), Verdict(True, favourite=True), None, PRICE, NOW, summary="Traže <AI> agenta.")
    assert msg.startswith("⭐ AI PROJEKT\n<b>Izrada AI agenta")
    assert "\n\n<i>Traže &lt;AI&gt; agenta.</i>\n\n" + LINK in msg


def test_no_other_emoji():
    msg = format_tender(umag(estimated_value=500000.0), Verdict(True, [LABEL_CHECK]), None, PRICE, NOW,
                        early_link_url="https://eojn.hr/prior-consultation-eo/5", summary="x")
    for e in ["🔔", "📣", "💶", "🔗", "📝", "⚠️", "🤖"]:
        assert e not in msg, e


def test_details_are_left_out():
    msg = format_tender(umag(), Verdict(True), DETAILS, PRICE, NOW)
    for part in ["AI agent koji čita", "Jamstvo", "najniža cijena", "Otvoreni postupak", "samo na tržištu"]:
        assert part not in msg, part


def test_missing_value_deadline_and_price():
    msg = format_tender(umag(estimated_value=None, deadline=None), Verdict(True), None, None, NOW)
    assert "Rok: nije naveden\n" in msg and "Vrijednost" not in msg and "Ponuda" not in msg


def test_day_grammar():
    one = format_tender(umag(deadline=datetime(2026, 10, 31, 10)), Verdict(True), None, None, NOW)
    today = format_tender(umag(deadline=datetime(2026, 10, 30, 23)), Verdict(True), None, None, NOW)
    eleven = format_tender(umag(deadline=datetime(2026, 11, 10, 10)), Verdict(True), None, None, NOW)
    assert "(još 1 dan)" in one and "(danas)" in today and "(još 11 dana)" in eleven


def test_notes_on_one_line():
    msg = format_tender(umag(estimated_value=500000.0), Verdict(True, [LABEL_CHECK]), None, None, NOW)
    assert "Napomena: provjeri · veliki projekt\n" in msg


def test_escapes_html():
    msg = format_tender(umag(name="A & B <test>", contracting_body="X & Y"), Verdict(True), None, None, NOW)
    assert "A &amp; B &lt;test&gt;" in msg and "X &amp; Y" in msg


def test_consultation():
    t = umag(kind="consultation", deadline=datetime(2026, 11, 6))
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert msg.startswith("RANA NAJAVA · prethodno savjetovanje\n<b>")
    assert "Primjedbe do: 06.11.2026.\n" in msg and "prior-consultation-eo" in msg


def test_favourite_consultation():
    msg = format_tender(umag(kind="consultation"), Verdict(True, favourite=True), None, None, NOW)
    assert msg.startswith("⭐ AI PROJEKT · RANA NAJAVA\n")


def test_prior_information_notice():
    t = umag(kind="pin", estimated_value=None, deadline=None)
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert msg.startswith("RANA NAJAVA\n<b>") and "Rok" not in msg


def test_early_link():
    msg = format_tender(umag(), Verdict(True), None, None, NOW, early_link_url="https://eojn.hr/prior-consultation-eo/5")
    assert "Ranije najavljeno savjetovanjem.\n" in msg


def test_change():
    msg = format_change("A & B", "https://eojn.hr/tender-eo/1", "Produljen rok. " * 50)
    assert msg.startswith("IZMJENA NATJEČAJA\n<b>A &amp; B</b>\n\n")
    assert msg.endswith('\n\n<a href="https://eojn.hr/tender-eo/1">Otvori na EOJN →</a>') and len(msg) < 350


def test_alert():
    msg = format_alert("HTTP 500 <x>")
    assert msg.startswith("<b>FinderNatječaj ne radi</b>") and "&lt;x&gt;" in msg
