from datetime import datetime

from finder.classify import LABEL_CHECK, Verdict
from finder.decide import Decision
from finder.message import format_alert, format_change, format_tender
from finder.models import Tender
from finder.pricing import PriceSuggestion

NOW = datetime(2026, 10, 30, 16, 0)


def umag(**kw) -> Tender:
    base = dict(kind="tender", id=110200, name="Izrada AI agenta na mrežnim stranicama Grada Umaga",
                contracting_body="GRAD UMAG", estimated_value=50000.0, cpv="72262000",
                cpv_label="72262000 - Usluge razvoja programske podrške",
                deadline=datetime(2026, 11, 15, 12, 0), procedure="Otvoreni postupak",
                published=NOW, plan_item_id=None)
    return Tender(**{**base, **kw})


def decision(**kw) -> Decision:
    base = dict(send=True, urgent=False, difficulty=None, fit=None, briefing=None, title=None, group=None,
                value=50000.0)
    return Decision(**{**base, **kw})


PRICE = PriceSuggestion(42000, 0.84, 0.71, 0.95, 40, "CPV 722…, 30–150 tis. €")


def test_tender_layout():
    msg = format_tender(umag(), Verdict(True), None, PRICE, NOW)
    assert msg == ("<b>Izrada AI agenta na mrežnim stranicama Grada Umaga</b>\n\n"
                   "🏛 GRAD UMAG\n"
                   "💰 <b>50.000 €</b> · ponuda ~42.000 €\n"
                   "⏰ Ponude do 15.11.2026. 12:00 (još 16 dana)")


def test_favourite_header():
    msg = format_tender(umag(), Verdict(True, favourite=True), None, PRICE, NOW)
    assert msg.startswith("⭐ AI PROJEKT\n<b>Izrada AI agenta")


def test_star_only_for_favourites():
    assert "⭐" not in format_tender(umag(), Verdict(True), None, PRICE, NOW)


def test_value_without_price():
    assert "💰 <b>50.000 €</b>\n" in format_tender(umag(), Verdict(True), None, None, NOW)


def test_missing_value_deadline_and_price():
    msg = format_tender(umag(estimated_value=None, deadline=None), Verdict(True), None, None, NOW)
    assert "⏰ Rok nije naveden" in msg and "💰" not in msg and "ponuda" not in msg


def test_day_grammar():
    one = format_tender(umag(deadline=datetime(2026, 10, 31, 10)), Verdict(True), None, None, NOW)
    today = format_tender(umag(deadline=datetime(2026, 10, 30, 23)), Verdict(True), None, None, NOW)
    eleven = format_tender(umag(deadline=datetime(2026, 11, 10, 10)), Verdict(True), None, None, NOW)
    assert "(još 1 dan)" in one and "(danas)" in today and "(još 11 dana)" in eleven


def test_deadline_time_shown_only_when_set():
    with_time = format_tender(umag(deadline=datetime(2026, 11, 20, 12, 0)), Verdict(True), None, None, NOW)
    midnight = format_tender(umag(deadline=datetime(2026, 11, 20)), Verdict(True), None, None, NOW)
    assert "⏰ Ponude do 20.11.2026. 12:00 (" in with_time
    assert "⏰ Ponude do 20.11.2026. (" in midnight


def test_labels_without_big_project_note():
    msg = format_tender(umag(estimated_value=500000.0), Verdict(True, [LABEL_CHECK]), None, None, NOW)
    assert msg.endswith("⚠️ provjeri") and "veliki projekt" not in msg


def test_escapes_html():
    msg = format_tender(umag(name="A & B <test>", contracting_body="X & Y"), Verdict(True), None, None, NOW)
    assert "A &amp; B &lt;test&gt;" in msg and "X &amp; Y" in msg


def test_consultation():
    t = umag(kind="consultation", deadline=datetime(2026, 11, 6))
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert msg.startswith("RANA NAJAVA · prethodno savjetovanje\n<b>")
    assert "⏰ Primjedbe do 06.11.2026." in msg


def test_favourite_consultation():
    msg = format_tender(umag(kind="consultation"), Verdict(True, favourite=True), None, None, NOW)
    assert msg.startswith("⭐ AI PROJEKT · RANA NAJAVA\n")


def test_prior_information_notice():
    t = umag(kind="pin", estimated_value=None, deadline=None)
    msg = format_tender(t, Verdict(True), None, None, NOW)
    assert msg.startswith("RANA NAJAVA\n<b>") and "⏰" not in msg


def test_early_link():
    msg = format_tender(umag(), Verdict(True), None, None, NOW,
                        early_link_url="https://eojn.hr/prior-consultation-eo/5")
    assert msg.endswith("Ranije najavljeno savjetovanjem.")


def test_no_text_link():
    assert "Otvori na EOJN" not in format_tender(umag(), Verdict(True), decision(), PRICE, NOW)


def test_urgent_header_first():
    msg = format_tender(umag(), Verdict(True, favourite=True), decision(urgent=True), None, NOW)
    assert msg.startswith("⚡ HITNO\n⭐ AI PROJEKT\n<b>")


def test_title_and_official_name():
    msg = format_tender(umag(), Verdict(True), decision(title="AI asistent za građane"), None, NOW)
    assert msg.startswith("<b>AI asistent za građane</b>\n"
                          "<i>Službeni naziv: Izrada AI agenta na mrežnim stranicama Grada Umaga</i>\n\n")


def test_difficulty_and_fit_line():
    both = format_tender(umag(), Verdict(True), decision(difficulty="Srednje", fit=8), None, NOW)
    assert both.endswith("🧩 Težina: Srednje · 🎯 8/10")
    only = format_tender(umag(), Verdict(True), decision(difficulty="Lako"), None, NOW)
    assert only.endswith("🧩 Težina: Lako")
    assert "🧩" not in format_tender(umag(), Verdict(True), decision(), None, NOW)


def test_group_after_value():
    msg = format_tender(umag(estimated_value=400000.0), Verdict(True), decision(value=60000.0, group="Grupa 2"),
                        PRICE, NOW)
    assert "💰 <b>60.000 €</b> · ponuda ~42.000 € · Grupa 2\n" in msg


def test_briefing_in_expandable_quote():
    msg = format_tender(umag(), Verdict(True), decision(briefing="Traže <AI> agenta. " + "x" * 700), None, NOW)
    assert "\n\n<blockquote expandable>Traže &lt;AI&gt; agenta. " in msg and msg.endswith("…</blockquote>")


def test_change():
    msg = format_change("A & B", "Produljen rok. " * 50)
    assert msg.startswith("IZMJENA NATJEČAJA\n<b>A &amp; B</b>\n\n") and len(msg) < 250
    assert "Otvori na EOJN" not in msg


def test_alert():
    msg = format_alert("HTTP 500 <x>")
    assert msg.startswith("<b>FinderNatječaj ne radi</b>") and "&lt;x&gt;" in msg


def test_long_title_shortened():
    msg = format_tender(umag(), Verdict(True), decision(title="AI " * 200), None, NOW)
    title = msg.split("</b>")[0].removeprefix("<b>")
    assert len(title) <= 121 and title.endswith("…")
