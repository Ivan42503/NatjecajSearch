import json
from types import SimpleNamespace

import pytest

from finder.assess import MAX_INPUT_CHARS, MODEL, SYSTEM, Assessment, assess

ANSWER = {"fit": 8, "difficulty": "Srednje", "briefing": "Chatbot za građane.", "title": "AI asistent",
          "group_name": "", "group_value": 0, "worth_big": False}


class FakeAnthropic:
    def __init__(self, text=None, stop_reason="end_turn"):
        self.calls = []
        text = json.dumps(ANSWER) if text is None else text
        response = SimpleNamespace(stop_reason=stop_reason, content=[
            SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)])
        self.messages = SimpleNamespace(create=lambda **kw: self.calls.append(kw) or response)


def run(client, notice="<p>Opis nabave: AI&nbsp;asistent</p><script>x()</script>", votes=()):
    return assess(notice, "Nabava usluge izrade", "Grad Varaždin", 45000.0, list(votes), client)


def test_parses_structured_answer():
    client = FakeAnthropic()
    assert run(client) == Assessment(fit=8, difficulty="Srednje", briefing="Chatbot za građane.",
                                     title="AI asistent", group_name="", group_value=0, worth_big=False)
    call = client.calls[0]
    assert call["model"] == MODEL == "claude-haiku-5-5"
    assert call["output_config"]["effort"] == "low"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert "betas" not in call and "fallbacks" not in call


def test_prompt_contains_plain_notice_and_votes():
    client = FakeAnthropic()
    run(client, votes=[{"vote": "+", "name": "Chatbot za grad", "value": 40000}])
    run(client)
    content = client.calls[0]["messages"][0]["content"]
    assert "Opis nabave: AI asistent" in content and "Chatbot za grad" in content
    assert "<p>" not in content and "x()" not in content
    assert client.calls[0]["system"] == client.calls[1]["system"] == SYSTEM


@pytest.mark.parametrize("stop_reason,text", [("refusal", None), ("max_tokens", None), ("end_turn", "not json")])
def test_refusal_max_tokens_or_bad_json_gives_none(stop_reason, text):
    assert run(FakeAnthropic(text=text, stop_reason=stop_reason)) is None


def test_fit_clamped():
    assert run(FakeAnthropic(text=json.dumps({**ANSWER, "fit": 14}))).fit == 10
    assert run(FakeAnthropic(text=json.dumps({**ANSWER, "fit": -2}))).fit == 0


def test_long_notice_capped():
    client = FakeAnthropic()
    run(client, notice="<p>" + "riječ " * 50000 + "</p>")
    assert len(client.calls[0]["messages"][0]["content"]) < MAX_INPUT_CHARS + 3000


def test_max_tokens_leaves_room_for_thinking():
    client = FakeAnthropic()
    run(client)
    assert client.calls[0]["max_tokens"] >= 8000
