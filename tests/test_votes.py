from datetime import datetime

from finder.models import Tender
from finder.state import State
from finder.votes import handle_updates, vote_buttons, voted_buttons

NOW = datetime(2026, 11, 2, 10, 0)
URL = "https://eojn.hr/tender-eo/1"


def state_with_tender():
    s = State()
    s.mark_sent(Tender(kind="tender", id=1, name="Chatbot", contracting_body="Grad", estimated_value=40000.0,
                       cpv="", cpv_label="", deadline=None, procedure="", published=NOW, plan_item_id=None),
                NOW, message_id=42)
    return s


def press(data, update_id=10, chat=-100, message_id=42):
    return {"update_id": update_id, "callback_query": {"id": f"cb{update_id}", "data": data,
                                                       "message": {"message_id": message_id, "chat": {"id": chat}}}}


def run(state, updates):
    edits, answers = [], []
    n = handle_updates(state, updates, "-100", lambda mid, b: edits.append((mid, b)),
                       lambda cid, text: answers.append(cid), NOW)
    return n, edits, answers


def test_vote_buttons_layout():
    assert vote_buttons(URL, "tender:1") == [
        [{"text": "🔗 Otvori na EOJN", "url": URL}],
        [{"text": "👍 Prati", "callback_data": "f|tender:1"}, {"text": "👎 Ne zanima", "callback_data": "n|tender:1"}]]
    assert voted_buttons(URL, "tender:1", "-")[1] == [{"text": "🚫 Ne zanima · ↩ Poništi", "callback_data": "u|tender:1"}]


def test_follow_edits_message_and_saves_vote():
    s = state_with_tender()
    n, edits, answers = run(s, [press("f|tender:1")])
    assert n == 1 and s.is_followed("tender:1") and s.votes[0]["vote"] == "+"
    assert edits == [(42, voted_buttons(URL, "tender:1", "+"))] and answers == ["cb10"]
    assert edits[0][1][1][0]["text"] == "✅ Pratim · ↩ Poništi"


def test_undo_restores_vote_buttons():
    s = state_with_tender()
    run(s, [press("f|tender:1")])
    n, edits, _ = run(s, [press("u|tender:1", update_id=11)])
    assert not s.is_followed("tender:1") and s.votes == []
    assert edits == [(42, vote_buttons(URL, "tender:1"))]


def test_unknown_key_ignored():
    s = state_with_tender()
    n, edits, _ = run(s, [press("f|tender:999", update_id=20)])
    assert n == 0 and edits == [] and s.update_offset == 21


def test_other_chat_ignored():
    s = state_with_tender()
    n, edits, _ = run(s, [press("f|tender:1", chat=-555)])
    assert n == 0 and edits == [] and not s.is_followed("tender:1")


def test_offset_is_last_update_plus_one():
    s = state_with_tender()
    run(s, [press("f|tender:1", update_id=10), {"update_id": 11}, press("garbage", update_id=12)])
    assert s.update_offset == 13


def test_callback_data_fits_64_bytes():
    assert len(f"f|consultation:{10**9}".encode()) <= 64
