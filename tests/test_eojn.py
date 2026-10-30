import json
from datetime import datetime
from pathlib import Path

import pytest

from finder.eojn import EojnClient, EojnError

FIX_HTML = (Path(__file__).parent / "fixtures" / "notices_all.html").read_text(encoding="utf-8")
TOKEN = "1176302d-f9b4-4e2e-9c7f-308bc79cf252"


class FakeResponse:
    def __init__(self, status, payload=None, text=""):
        self.status_code = status
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class Call:
    def __init__(self, url, params, headers):
        self.url, self.params, self.headers = url, params or {}, headers or {}


class FakeSession:
    """Replays scripted API responses; every page load returns the token page."""

    def __init__(self, page, api):
        self.page = page
        self.api = list(api)
        self.api_calls = []
        self.page_loads = 0
        self.headers = {}

    def get(self, url, params=None, headers=None, timeout=None):
        if "/api/" in url:
            self.api_calls.append(Call(url, params, headers))
            status, payload = self.api.pop(0)
            return FakeResponse(status, payload)
        self.page_loads += 1
        return FakeResponse(200, text=self.page)


def test_grid_sends_token_header_and_params():
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": [{"Id": 1}], "totalCount": 1})])
    rows = EojnClient(session=s, delay=0).grid("TendersAll", filter=["Id", "=", 1], sort_desc="NoticePublishDate", take=5)
    req = s.api_calls[0]
    assert rows == [{"Id": 1}]
    assert req.url.endswith("/api/searchgrid/TendersAll/get")
    assert req.headers["UserToken"] == TOKEN
    assert json.loads(req.params["filter"]) == ["Id", "=", 1]
    assert json.loads(req.params["sort"]) == [{"selector": "NoticePublishDate", "desc": True}]
    assert req.params["take"] == 5


def test_401_reinitialises_session_once():
    s = FakeSession(page=FIX_HTML, api=[(401, None), (200, {"data": []})])
    assert EojnClient(session=s, delay=0).grid("TendersAll") == []
    assert s.page_loads == 2


def test_second_401_raises():
    s = FakeSession(page=FIX_HTML, api=[(401, None), (401, None)])
    with pytest.raises(EojnError):
        EojnClient(session=s, delay=0).grid("TendersAll")


def test_non_json_raises():
    s = FakeSession(page=FIX_HTML, api=[(200, None)])
    with pytest.raises(EojnError):
        EojnClient(session=s, delay=0).grid("TendersAll")


def test_missing_token_raises():
    s = FakeSession(page="<html>promijenjena stranica</html>", api=[])
    with pytest.raises(EojnError):
        EojnClient(session=s, delay=0).grid("TendersAll")


def test_iter_recent_stops_at_since():
    page1 = [{"Id": i, "NoticePublishDate": f"2026-10-30T1{i}:00:00"} for i in range(9, -1, -1)]
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": page1})])
    client = EojnClient(session=s, delay=0)
    ids = [r["Id"] for r in client.iter_recent("TendersAll", "NoticePublishDate", datetime(2026, 10, 30, 15))]
    assert ids == [9, 8, 7, 6, 5]


def test_iter_recent_pages_until_short_page():
    page1 = [{"Id": i, "PublishDate": "2026-10-30T12:00:00"} for i in range(100)]
    page2 = [{"Id": 100, "PublishDate": "2026-10-30T11:00:00"}]
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": page1}), (200, {"data": page2})])
    rows = list(EojnClient(session=s, delay=0).iter_recent("TenderNotices", "PublishDate", datetime(2026, 10, 1)))
    assert len(rows) == 101
    assert s.api_calls[1].params["skip"] == 100


def test_notice_dms_id_picks_contract_notice():
    rows = [
        {"DocumentTypeShortName": "F14       ", "DmsId": "x"},
        {"DocumentTypeShortName": "F02       ", "DmsId": "abc"},
    ]
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": rows})])
    assert EojnClient(session=s, delay=0).notice_dms_id(42) == "abc"
    assert json.loads(s.api_calls[0].params["filter"]) == ["TenderId", "=", 42]


def test_iter_recent_passes_filter():
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": []})])
    list(EojnClient(session=s, delay=0).iter_recent("VContractRegisterPublic", "ContractDate",
                                                    datetime(2026, 1, 1), filter=["Cpv", "startswith", "72"]))
    assert json.loads(s.api_calls[0].params["filter"]) == ["Cpv", "startswith", "72"]


def test_429_waits_and_retries(monkeypatch):
    import finder.eojn as eojn
    sleeps = []
    monkeypatch.setattr(eojn.time, "sleep", sleeps.append)
    s = FakeSession(page=FIX_HTML, api=[(429, None), (429, None), (200, {"data": [{"Id": 1}]})])
    assert EojnClient(session=s, delay=0).grid("TendersAll") == [{"Id": 1}]
    assert sleeps == [60, 120]


def test_429_gives_up_after_retries(monkeypatch):
    import finder.eojn as eojn
    monkeypatch.setattr(eojn.time, "sleep", lambda s: None)
    s = FakeSession(page=FIX_HTML, api=[(429, None)] * 10)
    with pytest.raises(EojnError, match="429"):
        EojnClient(session=s, delay=0).grid("TendersAll")


def test_token_page_429_retried(monkeypatch):
    import finder.eojn as eojn
    monkeypatch.setattr(eojn.time, "sleep", lambda s: None)

    class Flaky(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            if "/api/" not in url and self.page_loads == 0:
                self.page_loads += 1
                return FakeResponse(429, text="")
            return super().get(url, params, headers, timeout)

    s = Flaky(page=FIX_HTML, api=[(200, {"data": []})])
    assert EojnClient(session=s, delay=0).grid("TendersAll") == []
