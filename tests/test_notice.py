from pathlib import Path

from finder.notice import NoticeDetails, parse_notice_html

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> NoticeDetails:
    return parse_notice_html((FIX / name).read_text(encoding="utf-8"))


def test_open_procedure_it_notice():
    d = load("notice_it_f02.html")
    assert d.description == "Nabava razvoja i nadogradnje aplikativnih rješenja registarskih sustava"
    assert d.criterion == "Cijena 30 %, Iskustvo stručnjaka 70 %"
    assert d.duration == "Rok završetka izvršenja je 12 mjeseci."
    assert d.guarantee is None
    assert d.requirements == [
        "reference (popis glavnih usluga)",
        "tehnički stručnjaci",
        "norme osiguranja kvalitete (npr. ISO 9001)",
    ]


def test_simple_procurement_notice():
    d = load("notice_it.html")
    assert d.description.startswith("Predmet nabave je razvoj integriranog sustava za upis studenata")
    assert d.criterion == "najniža cijena"
    assert d.duration == ("Okvirni planirani datum početka ugovora: 20.11.2026. "
                          "Okvirni planirani datum završetka ugovora 30.04.2027.")
    assert d.guarantee is None
    assert d.requirements == []


def test_bid_guarantee_and_weighted_criteria():
    d = load("notice_f02.html")
    assert d.guarantee == "Jamstvo za ozbiljnost ponude: 1.500,00 EUR"
    assert d.criterion == "Cijena 90 %, Jamstveni rok 10 %"
    assert d.duration == "Rok završetka izvršenja je 6 mjeseci."


def test_criterion_stops_before_explanation():
    html = ("<p>4.1.7. Kriterij za odabir ponude Cijena: Naziv kriterija Značaj Cijena 90 Kvaliteta: "
            "Naziv kriterija Značaj Trajanje podrške proizvođača 10 Naručitelj će uspoređivati cijene "
            "ponuda bez PDV-a. Opis kriterija cijene: piše se 2 puta</p><p>5. Administrativni podaci</p>")
    assert parse_notice_html(html).criterion == "Cijena 90 %, Trajanje podrške proizvođača 10 %"


def test_garbage_html_returns_empty():
    assert parse_notice_html("<html>nema ništa</html>") == NoticeDetails(None, None, None, None, [])


def test_description_truncated():
    html = "<p>Opis nabave: " + ("riječ " * 400) + "</p><p>4.1.1. Namjena</p>"
    d = parse_notice_html(html)
    assert len(d.description) <= 401 and d.description.endswith("…")
