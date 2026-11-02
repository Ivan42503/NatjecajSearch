from datetime import datetime, timedelta

from finder.assess import Assessment
from finder.classify import Verdict
from finder.decide import decide, needs_assessment
from finder.models import Tender

NOW = datetime(2026, 11, 2, 10, 0)
AI = Verdict(True, favourite=True)
PLAIN = Verdict(True)


def tender(value=45000.0, name="Izrada web aplikacije", deadline=NOW + timedelta(days=20), kind="tender"):
    return Tender(kind=kind, id=1, name=name, contracting_body="Grad", estimated_value=value, cpv="72212000",
                  cpv_label="", deadline=deadline, procedure="Otvoreni postupak", published=NOW, plan_item_id=None)


def assessment(fit=7, worth_big=False, group_name="", group_value=0, title="Web aplikacija za prijave"):
    return Assessment(fit=fit, difficulty="Lako", briefing="Brifing.", title=title, group_name=group_name,
                      group_value=group_value, worth_big=worth_big)


def test_rules_only_under_cap_sent():
    d = decide(tender(), PLAIN, None, NOW)
    assert d.send and d.difficulty == "Srednje" and d.fit is None and d.briefing is None


def test_over_cap_without_assessment_hidden_unless_ai():
    assert not decide(tender(313500), PLAIN, None, NOW).send
    d = decide(tender(313500), AI, None, NOW)
    assert d.send and d.difficulty == "Teško"


def test_no_value_passes():
    d = decide(tender(None), PLAIN, None, NOW)
    assert d.send and d.difficulty is None


def test_low_fit_hidden_but_ai_always_sent():
    assert not decide(tender(), PLAIN, assessment(fit=4), NOW).send
    d = decide(tender(), AI, assessment(fit=4), NOW)
    assert d.send and d.fit == 4


def test_big_worth_it_passes():
    assert decide(tender(250000), PLAIN, assessment(fit=7, worth_big=True), NOW).send
    assert not decide(tender(250000), PLAIN, assessment(fit=7, worth_big=False), NOW).send


def test_group_value_used_for_cap():
    d = decide(tender(400000), PLAIN, assessment(group_name="Grupa 2", group_value=60000), NOW)
    assert d.send and d.value == 60000 and d.group == "Grupa 2"


def test_zero_group_value_falls_back_to_estimate():
    assert decide(tender(80000), PLAIN, assessment(group_value=0), NOW).value == 80000


def test_urgent_within_7_days():
    assert decide(tender(deadline=NOW + timedelta(days=7)), PLAIN, None, NOW).urgent
    assert not decide(tender(deadline=NOW + timedelta(days=8)), PLAIN, None, NOW).urgent
    assert not decide(tender(deadline=None), PLAIN, None, NOW).urgent


def test_rule_difficulty():
    assert decide(tender(30000), PLAIN, None, NOW).difficulty == "Lako"
    assert decide(tender(30001), PLAIN, None, NOW).difficulty == "Srednje"
    assert decide(tender(20000, name="Razvoj portala; Grupa 1 - web"), PLAIN, None, NOW).difficulty == "Teško"


def test_assessment_fields_used():
    d = decide(tender(), PLAIN, assessment(), NOW)
    assert (d.difficulty, d.fit, d.briefing, d.title) == ("Lako", 7, "Brifing.", "Web aplikacija za prijave")


def test_title_none_when_same_as_name():
    assert decide(tender(), PLAIN, assessment(title=" izrada WEB aplikacije "), NOW).title is None


def test_rejected_by_rules_never_sent():
    assert not decide(tender(), Verdict(False), assessment(fit=10), NOW).send


def test_needs_assessment_only_for_sendable_tenders():
    assert needs_assessment(tender(), PLAIN)
    assert not needs_assessment(tender(), Verdict(False))
    assert not needs_assessment(tender(kind="consultation"), PLAIN)
