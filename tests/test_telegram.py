import pytest

import finder.telegram as telegram
from finder.telegram import send_message


class Resp:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.posts = []

    def post(self, url, json=None, timeout=None):
        self.posts.append((url, json))
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    sleeps = []
    monkeypatch.setattr(telegram.time, "sleep", sleeps.append)
    return sleeps


def test_posts_html_message():
    s = FakeSession([Resp(200, {"ok": True})])
    send_message("TOK", "-100", "<b>hi</b>", session=s)
    url, payload = s.posts[0]
    assert url == "https://api.telegram.org/botTOK/sendMessage"
    assert payload == {"chat_id": "-100", "text": "<b>hi</b>", "parse_mode": "HTML",
                       "disable_web_page_preview": True}


def test_429_retries_once_after_retry_after(no_sleep):
    s = FakeSession([Resp(429, {"ok": False, "parameters": {"retry_after": 7}}), Resp(200, {"ok": True})])
    send_message("TOK", "-100", "x", session=s)
    assert len(s.posts) == 2 and 7 in no_sleep


def test_error_raises_with_description():
    s = FakeSession([Resp(400, {"ok": False, "description": "Bad Request: chat not found"})])
    with pytest.raises(RuntimeError, match="chat not found"):
        send_message("TOK", "-100", "x", session=s)


def test_silent_disables_notification():
    s = FakeSession([Resp(200, {"ok": True})])
    send_message("TOK", "-100", "x", session=s, silent=True)
    assert s.posts[0][1]["disable_notification"] is True
