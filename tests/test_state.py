from datetime import datetime, timedelta

from finder.models import Tender
from finder.state import State

NOW = datetime(2026, 10, 30, 16, 0)


def tender(kind="tender", id=1, plan_item_id=None) -> Tender:
    return Tender(kind=kind, id=id, name="Izrada aplikacije", contracting_body="Grad", estimated_value=None,
                  cpv="72262000", cpv_label="", deadline=None, procedure="", published=NOW,
                  plan_item_id=plan_item_id)


def test_missing_file_is_empty(tmp_path):
    s = State.load(tmp_path / "state.json")
    assert s.initialized is False and s.last_run is None and s.alert_sent is False and s.sent == {}


def test_roundtrip(tmp_path):
    path = tmp_path / "data" / "state.json"
    s = State.load(path)
    s.initialized, s.last_run, s.alert_sent = True, NOW, True
    s.mark_sent(tender(), NOW)
    s.mark_key("change:9", NOW)
    s.save(path)
    loaded = State.load(path)
    assert loaded.initialized and loaded.last_run == NOW and loaded.alert_sent
    assert loaded.sent == s.sent
    assert loaded.sent["tender:1"]["url"] == "https://eojn.hr/tender-eo/1"


def test_was_sent_is_per_kind():
    s = State()
    s.mark_sent(tender(), NOW)
    assert s.was_sent("tender", 1) and not s.was_sent("consultation", 1)
    assert s.has_key("tender:1") and not s.has_key("change:1")


def test_find_by_plan_item_only_consultations():
    s = State()
    s.mark_sent(tender(kind="tender", id=1, plan_item_id=5), NOW)
    assert s.find_by_plan_item(5) is None
    s.mark_sent(tender(kind="consultation", id=2, plan_item_id=5), NOW)
    assert s.find_by_plan_item(5)["url"] == "https://eojn.hr/prior-consultation-eo/2"
    assert s.find_by_plan_item(None) is None


def test_prune_old_entries():
    s = State()
    s.mark_sent(tender(id=1), NOW - timedelta(days=401))
    s.mark_sent(tender(id=2), NOW - timedelta(days=399))
    s.prune(NOW)
    assert not s.was_sent("tender", 1) and s.was_sent("tender", 2)
