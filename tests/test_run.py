from datetime import datetime, timedelta
from pathlib import Path

import pytest

import finder.run as run
from finder.assess import Assessment
from finder.eojn import EojnError
from finder.models import Tender
from finder.run import run_once
from finder.state import State

NOW = datetime(2026, 10, 30, 16, 0)
NOTICE_HTML = (Path(__file__).parent / "fixtures" / "notice_it_f02.html").read_text(encoding="utf-8")


def row(id=1, name="Razvoj i nadogradnja aplikativnih rješenja registarskih sustava", cpv="72212000",
        deadline="2026-11-23T10:00:00", procedure="Otvoreni postupak", plan_item_id=None, status="Objavljen",
        value=45000.0, **kw):
    return {"Id": id, "TenderStatus": status, "Name": name, "ContractingBody": "FINA", "EstimatedValue": value,
            "CPVExtended": f"{cpv} - x", "SubmissionDeadline": deadline, "ProcedureType": procedure,
            "NoticePublishDate": "2026-10-29T10:00:00", "PlanItemId": plan_item_id,
            "PriorConsultClosingDate": kw.get("closing")}


class FakeClient:
    def __init__(self, grids=None, notices=(), document_error=False):
        self.grids = grids or {}
        self.notices = list(notices)
        self.document_error = document_error
        self.since = []
        self.documents = 0

    def iter_recent(self, name, date_field, since, filter=None):
        self.since.append((name, since))
        return iter(self.notices if name == "TenderNotices" else self.grids.get(name, []))

    def notice_dms_id(self, tender_id):
        return "dms"

    def document_html(self, dms_id):
        self.documents += 1
        if self.document_error:
            raise EojnError("dokument nedostupan")
        return NOTICE_HTML


class Outbox(list):
    """Collects sent messages with their sound setting and buttons; returns a message id like Telegram."""

    def __init__(self):
        super().__init__()
        self.silent = []
        self.buttons = []

    def __call__(self, html, silent=False, buttons=None):
        self.append(html)
        self.silent.append(silent)
        self.buttons.append(buttons)
        return 1000 + len(self)


def assessment(fit=8, **kw):
    base = dict(fit=fit, difficulty="Srednje", briefing="Traže registre.", title="Registri", group_name="",
                group_value=0, worth_big=False)
    return Assessment(**{**base, **kw})


class FakeAssess:
    def __init__(self, result=None, error=False):
        self.result = result if result is not None else assessment()
        self.error = error
        self.calls = []

    def __call__(self, notice_html, t, votes):
        self.calls.append((notice_html, t.id, list(votes)))
        if self.error:
            raise RuntimeError("API ne radi")
        return self.result


def go(client, state=None, stats=None, assess=None, now=NOW):
    state = state or State()
    out = Outbox()
    run_once(client, state, stats or {}, out, now, assess=assess)
    return out, state


def change(id, tender_id, text="Produljenje roka za dostavu ponuda."):
    return {"Id": id, "TenderId": tender_id, "DocumentTypeShortName": "F14       ", "TenderName": "x",
            "ModificationDescription": text}


def test_sends_it_tender_once():
    client = FakeClient({"TendersAll": [row()], "TendersSimple": [row()]})
    out, state = go(client)
    out2, _ = go(client, state)
    assert len(out) == 1 and out2 == []
    assert "FINA" in out[0] and out.buttons[0][0][0]["url"] == "https://eojn.hr/tender-eo/1"


def test_skips_non_it_expired_and_invite_only():
    client = FakeClient({"TendersAll": [
        row(id=1, name="Poljoprivredni traktor", cpv="16700000"),
        row(id=2, deadline="2026-10-01T10:00:00"),
        row(id=3, procedure="Jednostavna nabava - e-Dostava s pozivom odabranim GS"),
    ]})
    assert go(client)[0] == []


def test_first_run_looks_back_120_days_then_since_last_run():
    client = FakeClient()
    _, state = go(client)
    assert client.since[0][1] == NOW - timedelta(days=120)
    client.since.clear()
    run_once(client, state, {}, Outbox(), NOW + timedelta(hours=1))
    assert client.since[0][1] == NOW - timedelta(hours=6)


def test_does_not_download_notice_documents_without_key():
    client = FakeClient({"TendersAll": [row()]}, document_error=True)
    out, _ = go(client)
    assert len(out) == 1 and client.documents == 0


def test_price_suggestion_used():
    stats = {"IT|all": {"n": 100, "median": 0.8, "p25": 0.7, "p75": 0.9}}
    out, _ = go(FakeClient({"TendersAll": [row()]}), stats=stats)
    assert "~36.000 €" in out[0]


def test_buttons_attached_with_tender_key():
    out, state = go(FakeClient({"TendersAll": [row(id=4)]}))
    assert [b["callback_data"] for b in out.buttons[0][1]] == ["f|tender:4", "n|tender:4"]
    assert state.sent["tender:4"]["message_id"] == 1001


def test_change_only_for_followed():
    client = FakeClient({"TendersAll": [row()]}, notices=[change(50, 1), change(51, 999, "Nepoznati natječaj.")])
    out, state = go(client)
    assert len(out) == 1
    state.set_vote("tender:1", "+", NOW)
    client.notices.append(change(52, 1))
    out2, _ = go(client, state)
    assert len(out2) == 1 and "IZMJENA" in out2[0] and "Produljenje roka" in out2[0]
    assert out2.buttons[0] == [[{"text": "🔗 Otvori na EOJN", "url": "https://eojn.hr/tender-eo/1"}]]
    assert go(client, state)[0] == []


def test_change_before_follow_not_sent_later():
    client = FakeClient({"TendersAll": [row()]}, notices=[change(50, 1)])
    _, state = go(client)
    state.set_vote("tender:1", "+", NOW)
    assert go(client, state)[0] == []


def test_links_consultation_to_tender():
    client = FakeClient({"PriorConsultationsAll": [row(id=7, plan_item_id=5, deadline=None, closing="2026-11-06T00:00:00")]})
    out, state = go(client)
    assert "NAJAVA" in out[0]
    out2, _ = go(FakeClient({"TendersAll": [row(id=8, plan_item_id=5)]}), state)
    assert "Ranije najavljeno" in out2[0]


def test_followed_consultation_follows_tender():
    client = FakeClient({"PriorConsultationsAll": [row(id=7, plan_item_id=5, deadline=None, closing="2026-11-06T00:00:00")]})
    _, state = go(client)
    state.set_vote("consultation:7", "+", NOW)
    go(FakeClient({"TendersAll": [row(id=8, plan_item_id=5)]}), state)
    assert state.is_followed("tender:8")


def test_prior_information_notice():
    notices = [
        {"Id": 60, "TenderId": 70, "DocumentTypeShortName": "F01       ", "ContractingBody": "Grad",
         "TenderName": "Izrada informacijskog sustava za upravljanje imovinom", "PublishDate": "2026-10-29T10:00:00"},
        {"Id": 61, "TenderId": 71, "DocumentTypeShortName": "F01       ", "ContractingBody": "Grad",
         "TenderName": "Nabava goriva", "PublishDate": "2026-10-29T10:00:00"},
    ]
    out, state = go(FakeClient(notices=notices))
    assert len(out) == 1 and "NAJAVA" in out[0] and "provjeri" in out[0]
    assert out.buttons[0][1][0]["callback_data"] == "f|pin:60"
    assert state.sent["pin:60"]["message_id"] == 1001
    assert go(FakeClient(notices=notices), state)[0] == []


def test_assessment_used_and_shown():
    fake = FakeAssess()
    out, _ = go(FakeClient({"TendersAll": [row()]}), assess=fake)
    assert fake.calls[0][:2] == (NOTICE_HTML, 1)
    assert "<b>Registri</b>" in out[0] and "🎯 8/10" in out[0] and "Traže registre." in out[0]


def test_assessment_failure_falls_back_to_rules():
    out, _ = go(FakeClient({"TendersAll": [row()]}), assess=FakeAssess(error=True))
    assert len(out) == 1 and "🎯" not in out[0] and "🧩 Težina: Srednje" in out[0]
    out, _ = go(FakeClient({"TendersAll": [row()]}, document_error=True), assess=FakeAssess())
    assert len(out) == 1 and "🎯" not in out[0]


def test_low_fit_rejected_and_remembered():
    client = FakeClient({"TendersAll": [row()]})
    fake = FakeAssess(assessment(fit=3))
    out, state = go(client, assess=fake)
    out2, _ = go(client, state, assess=fake)
    assert out == [] and out2 == [] and len(fake.calls) == 1 and client.documents == 1


def test_over_cap_rejected_and_remembered():
    client = FakeClient({"TendersAll": [row(value=313500.0)]})
    out, state = go(client)
    assert out == [] and state.was_rejected("tender", 1)


def test_votes_passed_to_assessment():
    fake = FakeAssess()
    state = State()
    state.votes = [{"key": "tender:9", "vote": "+", "name": "Chatbot", "body": "Grad", "value": 1.0, "at": ""}]
    go(FakeClient({"TendersAll": [row()]}), state, assess=fake)
    assert fake.calls[0][2] == state.votes


def test_no_assessment_for_consultations():
    fake = FakeAssess()
    go(FakeClient({"PriorConsultationsAll": [row(id=7, deadline=None, closing="2026-11-06T00:00:00")]}), assess=fake)
    assert fake.calls == []


def test_urgent_rings_others_silent():
    client = FakeClient({"TendersAll": [row(id=1), row(id=2, deadline="2026-11-03T10:00:00"),
                                        row(id=3, name="Izrada AI asistenta za građane")]})
    out, _ = go(client)
    assert out.silent == [True, False, False] and out[1].startswith("⚡ HITNO")


class BrokenClient:
    def __init__(self, *a, **kw):
        pass

    def iter_recent(self, *a, **kw):
        raise EojnError("HTTP 500")


@pytest.fixture
def telegram_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "-100")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    sent = []
    monkeypatch.setattr(run, "send_message",
                        lambda token, chat, html, silent=False, buttons=None: sent.append(html) or len(sent))
    return sent


def test_main_alerts_once_on_failure(tmp_path, monkeypatch, telegram_env):
    monkeypatch.setattr(run, "EojnClient", BrokenClient)
    monkeypatch.setattr(run, "get_updates", lambda token, offset: [])
    argv = ["--state", str(tmp_path / "state.json"), "--prices", str(tmp_path / "none.json")]
    assert run.main(argv) == 1
    assert run.main(argv) == 1
    assert len(telegram_env) == 1 and "ne radi" in telegram_env[0]


def test_main_requires_telegram_env(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert run.main(["--state", str(tmp_path / "s.json")]) == 2


def test_croatian_now_is_naive_local_time():
    now = run.croatian_now()
    assert now.tzinfo is None and abs((now - datetime.now()).total_seconds()) < 3 * 3600


def test_state_saved_after_each_send():
    saves = []
    state = State()
    client = FakeClient({"TendersAll": [row(id=1), row(id=2)]})
    run_once(client, state, {}, Outbox(), NOW, save=lambda: saves.append(len(state.sent)))
    assert saves[:2] == [1, 2]


def test_first_run_notices_look_back_only_30_days():
    client = FakeClient()
    go(client)
    since = dict(client.since)
    assert since["TendersAll"] == NOW - timedelta(days=120)
    assert since["TenderNotices"] == NOW - timedelta(days=30)


def test_skips_finished_or_cancelled_procedures():
    client = FakeClient({"TendersAll": [row(id=1, deadline=None, status="Završen postupak"),
                                        row(id=2, deadline=None, status="Poništen")]})
    assert go(client)[0] == []


def test_preview_sends_newest_n_and_keeps_state():
    state = State()
    state.mark_sent(Tender.from_grid_row(row(id=1), "tender"), NOW)
    client = FakeClient({"TendersAll": [row(id=1), row(id=2), row(id=3)]})
    out = Outbox()
    assert run.preview(client, {}, out, NOW, n=2) == 2
    assert len(out) == 2 and all(m.startswith("TEST PORUKA\n") for m in out)
    assert out.buttons[0][0][0]["url"].endswith("tender-eo/1") and out.buttons[1][0][0]["url"].endswith("tender-eo/2")
    assert not state.was_sent("tender", 2)


def test_main_test_mode_does_not_touch_state(tmp_path, monkeypatch, telegram_env):
    monkeypatch.setattr(run, "EojnClient", lambda: FakeClient({"TendersAll": [row(id=1), row(id=2), row(id=3)]}))
    monkeypatch.setattr(run, "get_updates", lambda *a: pytest.fail("test mode must not read updates"))
    argv = ["--test", "2", "--state", str(tmp_path / "state.json"), "--prices", str(tmp_path / "none.json")]
    assert run.main(argv) == 0
    assert len(telegram_env) == 2 and not (tmp_path / "state.json").exists()


def test_main_dry_run_skips_updates(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(run, "EojnClient", lambda: FakeClient({"TendersAll": [row(id=1)]}))
    monkeypatch.setattr(run, "get_updates", lambda *a: pytest.fail("dry run must not read updates"))
    argv = ["--dry-run", "--state", str(tmp_path / "state.json"), "--prices", str(tmp_path / "none.json")]
    assert run.main(argv) == 0
    assert "FINA" in capsys.readouterr().out and not (tmp_path / "state.json").exists()


def test_main_processes_votes_before_run(tmp_path, monkeypatch, telegram_env):
    path = tmp_path / "state.json"
    state = State()
    state.mark_sent(Tender.from_grid_row(row(id=1), "tender"), NOW, message_id=5)
    state.save(path)
    edits = []
    press = {"update_id": 30, "callback_query": {"id": "cb", "data": "f|tender:1",
                                                 "message": {"message_id": 5, "chat": {"id": -100}}}}
    monkeypatch.setattr(run, "EojnClient", lambda: FakeClient())
    monkeypatch.setattr(run, "get_updates", lambda token, offset: [press])
    monkeypatch.setattr(run, "edit_buttons", lambda token, chat, mid, buttons: edits.append(mid))
    monkeypatch.setattr(run, "answer_callback", lambda token, cid, text: None)
    assert run.main(["--state", str(path), "--prices", str(tmp_path / "none.json")]) == 0
    loaded = State.load(path)
    assert loaded.is_followed("tender:1") and loaded.update_offset == 31 and edits == [5]


def test_main_vote_failure_does_not_block_run(tmp_path, monkeypatch, telegram_env):
    def boom(token, offset):
        raise RuntimeError("Telegram ne radi")
    monkeypatch.setattr(run, "EojnClient", lambda: FakeClient({"TendersAll": [row(id=1)]}))
    monkeypatch.setattr(run, "get_updates", boom)
    assert run.main(["--state", str(tmp_path / "state.json"), "--prices", str(tmp_path / "none.json")]) == 0
    assert len(telegram_env) == 1
