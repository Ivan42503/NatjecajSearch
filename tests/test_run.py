from datetime import datetime, timedelta
from pathlib import Path

import pytest

import finder.run as run
from finder.eojn import EojnError
from finder.models import Tender
from finder.run import run_once
from finder.state import State

NOW = datetime(2026, 10, 30, 16, 0)
NOTICE_HTML = (Path(__file__).parent / "fixtures" / "notice_it_f02.html").read_text(encoding="utf-8")


def row(id=1, name="Razvoj i nadogradnja aplikativnih rješenja registarskih sustava", cpv="72212000",
        deadline="2026-11-23T10:00:00", procedure="Otvoreni postupak", plan_item_id=None, status="Objavljen", **kw):
    return {"Id": id, "TenderStatus": status, "Name": name, "ContractingBody": "FINA", "EstimatedValue": 135000.0,
            "CPVExtended": f"{cpv} - x", "SubmissionDeadline": deadline, "ProcedureType": procedure,
            "NoticePublishDate": "2026-10-29T10:00:00", "PlanItemId": plan_item_id,
            "PriorConsultClosingDate": kw.get("closing")}


class FakeClient:
    def __init__(self, grids=None, notices=(), document_error=False):
        self.grids = grids or {}
        self.notices = list(notices)
        self.document_error = document_error
        self.since = []

    def iter_recent(self, name, date_field, since, filter=None):
        self.since.append((name, since))
        return iter(self.notices if name == "TenderNotices" else self.grids.get(name, []))

    def notice_dms_id(self, tender_id):
        return "dms"

    def document_html(self, dms_id):
        if self.document_error:
            raise EojnError("dokument nedostupan")
        return NOTICE_HTML


class Outbox(list):
    """Collects sent messages; `silent` remembers which ones were sent without a sound."""

    def __init__(self):
        super().__init__()
        self.silent = []

    def __call__(self, html, silent=False):
        self.append(html)
        self.silent.append(silent)


def go(client, state=None, stats=None, summarize=None):
    state = state or State()
    out = Outbox()
    run_once(client, state, stats or {}, out, NOW, summarize=summarize)
    return out, state


def test_sends_it_tender_once():
    client = FakeClient({"TendersAll": [row()], "TendersSimple": [row()]})
    out, state = go(client)
    out2, _ = go(client, state)
    assert len(out) == 1 and out2 == []
    assert "FINA" in out[0] and "https://eojn.hr/tender-eo/1" in out[0]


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
    run_once(client, state, {}, [].append, NOW + timedelta(hours=1))
    assert client.since[0][1] == NOW - timedelta(hours=6)


def test_does_not_download_notice_documents():
    out, _ = go(FakeClient({"TendersAll": [row()]}, document_error=True))
    assert len(out) == 1


def test_price_suggestion_used():
    stats = {"IT|all": {"n": 100, "median": 0.8, "p25": 0.7, "p75": 0.9}}
    out, _ = go(FakeClient({"TendersAll": [row()]}), stats=stats)
    assert "~108.000 €" in out[0]


def test_change_notice_for_sent_tender():
    notices = [
        {"Id": 50, "TenderId": 1, "DocumentTypeShortName": "F14       ", "TenderName": "x",
         "ModificationDescription": "Produljenje roka za dostavu ponuda."},
        {"Id": 51, "TenderId": 999, "DocumentTypeShortName": "F14       ", "TenderName": "y",
         "ModificationDescription": "Nepoznati natječaj."},
    ]
    client = FakeClient({"TendersAll": [row()]}, notices=notices)
    out, state = go(client)
    assert len(out) == 2 and "Produljenje roka" in out[1] and "IZMJENA" in out[1]
    assert go(client, state)[0] == []


def test_links_consultation_to_tender():
    client = FakeClient({"PriorConsultationsAll": [row(id=7, plan_item_id=5, deadline=None, closing="2026-11-06T00:00:00")]})
    out, state = go(client)
    assert "NAJAVA" in out[0]
    out2, _ = go(FakeClient({"TendersAll": [row(id=8, plan_item_id=5)]}), state)
    assert "Ranije najavljeno" in out2[0]


def test_prior_information_notice():
    notices = [
        {"Id": 60, "TenderId": 70, "DocumentTypeShortName": "F01       ", "ContractingBody": "Grad",
         "TenderName": "Izrada informacijskog sustava za upravljanje imovinom", "PublishDate": "2026-10-29T10:00:00"},
        {"Id": 61, "TenderId": 71, "DocumentTypeShortName": "F01       ", "ContractingBody": "Grad",
         "TenderName": "Nabava goriva", "PublishDate": "2026-10-29T10:00:00"},
    ]
    out, state = go(FakeClient(notices=notices))
    assert len(out) == 1 and "NAJAVA" in out[0] and "provjeri" in out[0]
    assert go(FakeClient(notices=notices), state)[0] == []


class BrokenClient:
    def __init__(self, *a, **kw):
        pass

    def iter_recent(self, *a, **kw):
        raise EojnError("HTTP 500")


def test_main_alerts_once_on_failure(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(run, "EojnClient", BrokenClient)
    monkeypatch.setattr(run, "send_message", lambda token, chat, html, silent=False: sent.append(html))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")
    argv = ["--state", str(tmp_path / "state.json"), "--prices", str(tmp_path / "none.json")]
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert run.main(argv) == 1
    assert run.main(argv) == 1
    assert len(sent) == 1 and "ne radi" in sent[0]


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


def test_only_favourites_ring():
    client = FakeClient({"TendersAll": [row(id=1), row(id=2, name="Izrada AI asistenta za građane")]})
    out, _ = go(client)
    assert out.silent == [True, False]


def test_summary_from_notice_document():
    seen = []
    out, _ = go(FakeClient({"TendersAll": [row()]}), summarize=lambda html: seen.append(html) or "Traže registre.")
    assert seen == [NOTICE_HTML] and "<i>Traže registre.</i>" in out[0]


def test_summary_failure_still_sends():
    def boom(html):
        raise RuntimeError("API ne radi")
    out, _ = go(FakeClient({"TendersAll": [row()]}), summarize=boom)
    assert len(out) == 1 and "<i>" not in out[0]


def test_no_summary_for_consultations():
    seen = []
    go(FakeClient({"PriorConsultationsAll": [row(id=7, deadline=None, closing="2026-11-06T00:00:00")]}),
       summarize=lambda html: seen.append(html) or "x")
    assert seen == []


def test_preview_sends_newest_n_and_keeps_state():
    state = State()
    state.mark_sent(Tender.from_grid_row(row(id=1), "tender"), NOW)
    client = FakeClient({"TendersAll": [row(id=1), row(id=2), row(id=3)]})
    out = Outbox()
    assert run.preview(client, {}, out, NOW, n=2) == 2
    assert len(out) == 2 and all(m.startswith("TEST PORUKA\n") for m in out)
    assert "tender-eo/1" in out[0] and "tender-eo/2" in out[1]
    assert not state.was_sent("tender", 2)


def test_main_test_mode_does_not_touch_state(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(run, "EojnClient", lambda: FakeClient({"TendersAll": [row(id=1), row(id=2), row(id=3)]}))
    monkeypatch.setattr(run, "send_message", lambda token, chat, html, silent=False: sent.append(html))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    argv = ["--test", "2", "--state", str(tmp_path / "state.json"), "--prices", str(tmp_path / "none.json")]
    assert run.main(argv) == 0
    assert len(sent) == 2 and not (tmp_path / "state.json").exists()
