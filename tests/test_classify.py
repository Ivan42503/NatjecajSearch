import pytest

from finder.classify import LABEL_CHECK, LABEL_INCUMBENT, classify

# Real EOJN names seen 2026-10-30 plus a few typical ones.
CASES = [
    ("Poljoprivredni traktor s priključcima", "16700000", False, []),
    ("Penetracijsko testiranje IT i OT infrastrukture", "72000000", False, []),
    ("Podrška i održavanje sustava ROMAN ANYWHERE", "72267100", True, [LABEL_INCUMBENT]),
    ("Održavanje i nadogradnja IT aplikacije e Transplant", "72610000", True, []),
    ("Konsolidacija, migracija IT sustava i implementacija rješenja za upravljanje podrškom Grada Rovinja-Rovigno", "48000000", True, []),
    ("Oracle licence i pripadajuće usluge", "48000000", False, []),
    ("Licence za izdavanje digitalnih certifikata", "48980000", False, []),
    ("Produljenje licenciranog softwera za potrebe Jedinstvenog kontaktnog centra (JKC)", "48333000", False, []),
    ("Nadogradnja modula Informacijskog sustava prostornog uređenja eGrađevinski dnevnik i eGrađevinska dozvola", "72222200", True, []),
    ("Usluga razvoja i unapređenja sustava kvalitete plina", "72211000", True, []),
    ("Usluga uspostave informacijsko-edukacijske mrežne platforme o prilagodbi klimatskim promjenama", "72262000", True, []),
    ("Nabava usluge održavanje, upravljanje i objava sadržaja na mrežnim stranicama te društvenim mrežama APN-a", "72260000", True, []),
    ("Održavanje slobodne programske podrške na primjeni otvorenih standarda iz područja IKT IS MF", "72610000", True, []),
    ("Izrada AI agenta na mrežnim stranicama Grada Umaga", "72262000", True, []),
    ("Izrada nove mrežne stranice Općine Malinska", "72413000", True, []),
    ("Hosting mrežnih stranica", "72415000", False, []),
    ("Usluge unosa podataka", "72310000", False, []),
    ("Nabava računala i monitora", "30213000", False, []),
    ("Toneri za pisače", "30125000", False, []),
    ("Usluge informatičkog savjetovanja", "72220000", False, []),
    ("Usluge vezane uz informacijsku tehnologiju", "72500000", True, [LABEL_CHECK]),
    ("Izrada mobilne aplikacije za turiste", "79341000", True, [LABEL_CHECK]),
    # Live noise found 2026-10-30 — must not be sent.
    ("Radovi na ugradnji vertikalno podizne platforme u Osnovnoj školi Vidovec", "45313100", False, []),
    ("DODATNI GRIJAČI RASHLADNE TEKUĆINE (WEBASTO, EBERSPACHER)", "39715100", False, []),
    ("Holter tlaka - KMAT komplet sa programskim paketom (5 kom), sve  Ispostave", "33100000", False, []),
    ("Održavanje informatičke opreme i sistemskog softvera informacijskog sustava Ministarstva financija", "50312000", False, []),
    ("Nabava i obnova licenci za VDI virtualizacijsku platformu", "48700000", False, []),
    ("EVV 3/26 NAJAM MICROSOFT LICENCI", "72268000", False, []),
    ("Usluge održavanja ARIS softverskih licenci", "72267000", False, []),
    ("Nabava pretplate na Admin alate", "72267000", False, []),
    ("Usluga implementacije EDR, NDR i DLP rješenja - ponavljanje", "72000000", False, []),
    ("Pishing kampanja", "72600000", False, []),
    ("Usluga Sigurnosno-operativnog centra", "72600000", False, []),
    ("Sigurnosna platforma za proaktivnu zaštitu i nadzor SAP sustava", "48000000", False, []),
    ("Nabava vatrozidnog sustava i implementacija", "48730000", False, []),
    ("USLUGA UPRAVLJANJA PROJEKTOM", "72224000", False, []),
    # Live hits that must stay.
    ("AI Grada - Licenca, implemetacija i održavanje", "72212000", True, []),
    ("Redovno, adaptivno održavanje, nadogradnja licenci poslovno informacijskog sustava HsERP (Faza 1)", "72267100", True, []),
    ("Nadogradnja programskog sustava za trajni nadzor kvalitete električne energije", "71300000", True, [LABEL_CHECK]),
    ("Nabava GIS aplikacije", "71242000", True, [LABEL_CHECK]),
    ("Reimplementacija Bolničkog informacijskog sustava - Faza 3", "72000000", True, []),
    # Final review: exclusion words must not drop real development work.
    ("Razvoj informacijskog sustava za unutarnju reviziju", "72262000", True, []),
    ("Izrada platforme za kibernetičku sigurnost", "72262000", True, []),
    ("Izrada mobilne aplikacije za skeniranje računa", "72262000", True, []),
    ("Izrada aplikacije za praćenje revizijskih nalaza", "72212000", True, []),
    ("Usluge revizije informacijskog sustava", "72000000", False, []),
    # Full dry run 2026-10-30: hardware hidden under CPV 48.
    ("Mali mrežni poslužitelji", "48822000", False, []),
    ("Serveri i serverska oprema", "48820000", False, []),
    ("Glavni razglasni sustav (FOH), subwooferi i pripadajući sustavi", "48952000", False, []),
    ("Nabava dodatnih sustava za kibernetičku sigurnost sukladno NIS2 prilagodbi", "48730000", False, []),
]


@pytest.mark.parametrize("name,cpv,send,labels", CASES)
def test_classify(name, cpv, send, labels):
    v = classify(name, cpv)
    assert v.send is send
    if send:
        assert v.labels == labels


def test_equipment_never_sent_even_with_dev_words():
    assert classify("Nabava računala i izrada aplikacije", "30213000").send is False


def test_unknown_cpv_without_dev_words_not_sent():
    assert classify("Izgradnja nogostupa", "").send is False


def test_non_it_cpv_needs_software_word_not_generic_izrada():
    assert classify("Izrada projektne dokumentacije za rekonstrukciju ceste", "71320000").send is False
    assert classify("Razvoj turističke ponude", "79400000").send is False


@pytest.mark.parametrize("name", [
    "Izrada AI asistenta za Grad Split",
    "Izrada AI agenta na mrežnim stranicama Grada Umaga",
    "Uspostava virtualnog asistenta za građane",
    "Razvoj chatbota za turističku zajednicu",
    "Sustav temeljen na umjetnoj inteligenciji za obradu predmeta",
    "Implementacija LLM rješenja za pretraživanje dokumentacije",
])
def test_ai_projects_are_favourites(name):
    v = classify(name, "72262000")
    assert v.send and v.favourite


def test_ordinary_dev_is_not_favourite():
    assert classify("Izrada mrežne stranice Grada", "72262000").favourite is False


@pytest.mark.parametrize("name", [
    "E-ticketing faza 2; Grupa 1 - Unapređenje sigurnosti postojećeg sustava implementacijom video nadzora; Grupa 2 - Nadogradnja e-ticketing sustava",
    "Nadogradnja sustava videonadzora",
    "Nabava hardvera i razvoj aplikacije",
    "Implementacija ERP sustava",
    "Uspostava sustava za planiranje resursa poduzeća",
])
def test_new_exclusions(name):
    assert not classify(name, "72212000").send


def test_gis_and_apps_still_pass():
    assert classify("Nabava usluge razvoja i implementacije geografskog informacijskog sustava (GIS platforme)", "72212000").send
    assert classify("Izrada mobilne aplikacije za građane", "72212000").send
