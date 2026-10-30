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


def test_message_is_short_summary():
    msg = format_tender(umag(), Verdict(True), DETAILS, PRICE, NOW)
    assert msg == ("🔔 <b>Izrada AI agenta na mrežnim stranicama Grada Umaga</b>\n"
                   "GRAD UMAG · 50.000 € · rok 15.11. (16 dana)\n"
                   "💶 Ponuda: ~42.000 €\n"
                   "🔗 https://eojn.hr/tender-eo/110200")


def test_details_are_left_out():
    msg = format_tender(umag(), Verdict(True), DETAILS, PRICE, NOW)
    for part in ["AI agent koji čita", "Jamstvo", "najniža cijena", "Otvoreni postupak", "samo na tržištu"]:
        assert part not in msg, part


def test_missing_value_deadline_and_price():
    msg = format_tender(umag(estimated_value=None, deadline=None), Verdict(True), None, None, NOW)
    assert "GRAD UMAG · rok nije naveden\n" in msg and "Ponuda" not in msg


def test_labels_and_large_value_on_one_line():
    msg = format_tender(umag(estimated_value=500000.0), Verdict(True, [LABEL_CHECK]), None, None, NOW)
    assert "⚠️ provjeri · veliki projekt\n" in msg


def test_escapes_html():
    msg = format_tender(umag(name="A & B <test>", contracting_body="X & Y"), Verdict(True), None, None, NOW)
    assert "A &amp; B &lt;test&gt;" in msg and "X &amp; Y" in msg


def test_consultation_is_marked_as_early():
    t = umag(kind="consultation", deadline=datetime(2026, 11, 6))
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert msg.startswith("📣 <b>") and "najava · primjedbe do 06.11." in msg
    assert "prior-consultation-eo" in msg


def test_prior_information_notice():
    t = umag(kind="pin", estimated_value=None, deadline=None)
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert msg.startswith("📣 <b>") and "GRAD UMAG · najava\n" in msg and "rok" not in msg


def test_early_link_is_one_short_line():
    msg = format_tender(umag(), Verdict(True), None, None, NOW, early_link_url="https://eojn.hr/prior-consultation-eo/5")
    assert "📣 ranije najavljeno" in msg and "prior-consultation-eo/5" not in msg


def test_change_is_short():
    msg = format_change("A & B", "https://eojn.hr/tender-eo/1", "Produljen rok. " * 50)
    assert msg.startswith("✏️ Izmjena: <b>A &amp; B</b>\n") and msg.endswith("🔗 https://eojn.hr/tender-eo/1")
    assert len(msg) < 300


def test_alert():
    assert "FinderNatječaj" in format_alert("HTTP 500 <x>") and "&lt;x&gt;" in format_alert("HTTP 500 <x>")


def test_favourite_is_starred():
    msg = format_tender(umag(), Verdict(True, favourite=True), None, PRICE, NOW)
    assert msg.startswith("⭐🤖 <b>AI · Izrada AI agenta")


def test_favourite_early_notice_is_starred():
    msg = format_tender(umag(kind="consultation"), Verdict(True, favourite=True), None, None, NOW)
    assert msg.startswith("⭐📣 <b>AI · ")


def test_summary_line_after_info():
    msg = format_tender(umag(), Verdict(True), None, PRICE, NOW, summary="Traže <AI> agenta.")
    assert msg.split("\n")[2] == "📝 Traže &lt;AI&gt; agenta."
