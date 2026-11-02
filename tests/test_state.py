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


def test_roundtrip_votes_and_offset(tmp_path):
    path = tmp_path / "state.json"
    s = State()
    s.mark_sent(tender(), NOW, message_id=55)
    s.set_vote("tender:1", "+", NOW)
    s.update_offset = 101
    s.save(path)
    loaded = State.load(path)
    assert loaded.update_offset == 101 and loaded.votes == s.votes and loaded.sent["tender:1"]["message_id"] == 55


def test_rejected_keys():
    s = State()
    assert not s.was_rejected("tender", 1)
    s.mark_rejected(tender(), NOW)
    assert s.was_rejected("tender", 1) and not s.was_sent("tender", 1)


def test_vote_follow_and_undo():
    s = State()
    s.mark_sent(tender(), NOW)
    assert not s.is_followed("tender:1")
    entry = s.set_vote("tender:1", "+", NOW)
    assert entry["followed"] and s.is_followed("tender:1")
    assert s.votes == [{"key": "tender:1", "vote": "+", "name": "Izrada aplikacije", "body": "Grad",
                        "value": None, "at": NOW.isoformat()}]
    s.set_vote("tender:1", "-", NOW)
    assert not s.is_followed("tender:1") and [v["vote"] for v in s.votes] == ["-"]
    s.set_vote("tender:1", "0", NOW)
    assert not s.is_followed("tender:1") and s.votes == []


def test_vote_unknown_key_returns_none():
    s = State()
    assert s.set_vote("tender:9", "+", NOW) is None and s.votes == []


def test_votes_capped_at_200():
    s = State()
    for i in range(205):
        s.mark_sent(tender(id=i), NOW)
        s.set_vote(f"tender:{i}", "+", NOW)
    assert len(s.votes) == 200 and s.votes[-1]["key"] == "tender:204"


def test_followed_plan_item():
    s = State()
    s.mark_sent(tender(kind="consultation", id=3, plan_item_id=77), NOW)
    assert not s.followed_plan_item(77)
    s.set_vote("consultation:3", "+", NOW)
    assert s.followed_plan_item(77) and not s.followed_plan_item(None)


def test_old_state_file_loads(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"initialized": true, "last_run": null, "alert_sent": false, "sent": {}}', encoding="utf-8")
    s = State.load(path)
    assert s.votes == [] and s.update_offset is None


def test_prune_keeps_votes():
    s = State()
    s.mark_sent(tender(), NOW - timedelta(days=500))
    s.set_vote("tender:1", "+", NOW)
    s.prune(NOW)
    assert len(s.votes) == 1


def test_follow_consultation_after_tender_sent():
    s = State()
    s.mark_sent(tender(kind="consultation", id=3, plan_item_id=77), NOW)
    s.mark_sent(tender(kind="tender", id=4, plan_item_id=77), NOW)
    s.set_vote("consultation:3", "+", NOW)
    assert s.is_followed("tender:4")
