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


def test_full_message_contains_key_lines():
    msg = format_tender(umag(), Verdict(True), DETAILS, PRICE, NOW)
    for part in ["Novi IT natječaj", "GRAD UMAG", "50.000 €", "15.11.2026. 12:00", "još 16 dana",
                 "kriterij: najniža cijena", "AI agent koji čita", "Jamstvo za ozbiljnost ponude",
                 "reference (popis glavnih usluga)", "~42.000 €", "84 %", "71–95 %", "Ispod 71 %",
                 "samo na tržištu", "https://eojn.hr/tender-eo/110200"]:
        assert part in msg, part


def test_missing_value_and_deadline():
    msg = format_tender(umag(estimated_value=None, deadline=None), Verdict(True), None, None, NOW)
    assert "Procijenjena vrijednost: nije navedena" in msg
    assert "Rok za ponude: nije naveden" in msg
    assert "Prijedlog cijene: ~" not in msg and "premalo podataka" not in msg


def test_no_price_data_says_so():
    msg = format_tender(umag(), Verdict(True), None, None, NOW)
    assert "Prijedlog cijene: premalo podataka o sličnim poslovima." in msg


def test_labels_and_large_value():
    msg = format_tender(umag(estimated_value=500000.0), Verdict(True, [LABEL_CHECK]), None, None, NOW)
    assert "⚠️ provjeri" in msg and "veliki projekt" in msg


def test_escapes_html():
    msg = format_tender(umag(name="A & B <test>"), Verdict(True), None, None, NOW)
    assert "A &amp; B &lt;test&gt;" in msg


def test_truncates_to_4096():
    long = NoticeDetails("x " * 5000, None, None, None, ["y" * 3000, "z" * 3000])
    assert len(format_tender(umag(), Verdict(True), long, PRICE, NOW)) <= 4096


def test_consultation_header_and_comment_deadline():
    t = umag(kind="consultation", deadline=datetime(2026, 11, 6))
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert "Rana najava — prethodno savjetovanje" in msg and "Rok za primjedbe: 06.11.2026." in msg
    assert "prior-consultation-eo" in msg


def test_prior_information_notice_header():
    t = umag(kind="pin", estimated_value=None, deadline=None)
    msg = format_tender(t, Verdict(True, [LABEL_CHECK]), None, None, NOW)
    assert "Rana najava — prethodna informacijska obavijest" in msg
    assert "Rok za" not in msg and "https://eojn.hr/tender-eo/110200" in msg


def test_early_link():
    msg = format_tender(umag(), Verdict(True), None, None, NOW, early_link_url="https://eojn.hr/prior-consultation-eo/5")
    assert "Najavljeno ranije savjetovanjem: https://eojn.hr/prior-consultation-eo/5" in msg


def test_change_and_alert():
    assert "Izmjena natječaja" in format_change("A & B", "https://eojn.hr/tender-eo/1", "Produljen rok.")
    assert "A &amp; B" in format_change("A & B", "https://eojn.hr/tender-eo/1", "x")
    assert "FinderNatječaj" in format_alert("HTTP 500 <x>") and "&lt;x&gt;" in format_alert("HTTP 500 <x>")
