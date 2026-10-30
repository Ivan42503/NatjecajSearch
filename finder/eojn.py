"""Client for the internal EOJN RH grid API (anonymous session + UserToken)."""

import json
import re
import time
from datetime import datetime
from typing import Iterator

import requests

from finder.models import BASE_URL, parse_date

TOKEN_RE = re.compile(r'id="uiUserToken" value="([^"]+)"')
CONTRACT_NOTICE_TYPES = ("F02", "F05", "JavPoz")
RATE_LIMIT_WAITS = (60, 120, 240)  # seconds to back off when EOJN answers 429


class EojnError(Exception):
    pass


class EojnClient:
    def __init__(self, session=None, delay: float = 2.0):
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = "Mozilla/5.0"
        self.delay = delay
        self.token: str | None = None

    def _wait(self) -> None:
        if self.delay:
            time.sleep(self.delay)

    def _get(self, url: str, params: dict | None = None, headers: dict | None = None):
        """GET with the polite delay; backs off and retries when EOJN rate-limits (429)."""
        for wait in RATE_LIMIT_WAITS + (None,):
            self._wait()
            resp = self.session.get(url, params=params, headers=headers, timeout=60)
            if resp.status_code != 429:
                return resp
            if wait is None:
                raise EojnError(f"EOJN: HTTP 429 (previše zahtjeva) za {url}")
            time.sleep(wait)

    def _init_session(self) -> None:
        resp = self._get(f"{BASE_URL}/notices-all")
        match = TOKEN_RE.search(resp.text or "")
        if not match:
            raise EojnError("EOJN: nije pronađen uiUserToken na stranici notices-all")
        self.token = match.group(1)

    def _get_api(self, url: str, params: dict):
        if self.token is None:
            self._init_session()
        for attempt in range(2):
            resp = self._get(url, params=params, headers={"UserToken": self.token})
            if resp.status_code == 401 and attempt == 0:
                self._init_session()
                continue
            if resp.status_code != 200:
                raise EojnError(f"EOJN: HTTP {resp.status_code} za {url}")
            try:
                return resp.json()
            except ValueError as exc:
                raise EojnError(f"EOJN: odgovor nije JSON za {url}") from exc
        raise EojnError(f"EOJN: HTTP 401 za {url}")

    def grid(self, name: str, *, filter: list | None = None, sort_desc: str | None = None,
             skip: int = 0, take: int = 100) -> list[dict]:
        params = {"skip": skip, "take": take}
        if filter is not None:
            params["filter"] = json.dumps(filter)
        if sort_desc:
            params["sort"] = json.dumps([{"selector": sort_desc, "desc": True}])
        data = self._get_api(f"{BASE_URL}/api/searchgrid/{name}/get", params)
        return data.get("data") or []

    def iter_recent(self, name: str, date_field: str, since: datetime,
                    filter: list | None = None) -> Iterator[dict]:
        """Yield rows newest-first until one is older than `since`."""
        skip, take = 0, 100
        while True:
            rows = self.grid(name, filter=filter, sort_desc=date_field, skip=skip, take=take)
            for row in rows:
                published = parse_date(row.get(date_field))
                if published is not None and published < since:
                    return
                yield row
            if len(rows) < take:
                return
            skip += take

    def notice_dms_id(self, tender_id: int) -> str | None:
        for row in self.grid("TenderNotices", filter=["TenderId", "=", tender_id]):
            if (row.get("DocumentTypeShortName") or "").strip().startswith(CONTRACT_NOTICE_TYPES):
                return row.get("DmsId")
        return None

    def document_html(self, dms_id: str) -> str:
        if self.token is None:
            self._init_session()
        resp = self._get(f"{BASE_URL}/GetDocument.ashx", params={"id": dms_id, "userToken": self.token})
        if resp.status_code != 200:
            raise EojnError(f"EOJN: HTTP {resp.status_code} za dokument {dms_id}")
        return resp.text
