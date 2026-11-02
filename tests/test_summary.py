from types import SimpleNamespace

from finder.summary import MAX_INPUT_CHARS, MODEL, summarize


class FakeAnthropic:
    def __init__(self, text="Traže AI asistenta koji odgovara građanima.", stop_reason="end_turn"):
        self.calls = []
        response = SimpleNamespace(stop_reason=stop_reason, content=[
            SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=f"  {text}\n")])
        self.messages = SimpleNamespace(create=lambda **kw: self.calls.append(kw) or response)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: self.calls.append(kw) or response))


def test_sends_plain_notice_text_and_returns_summary():
    client = FakeAnthropic()
    out = summarize("<p>Opis nabave: AI&nbsp;asistent</p><script>x()</script>", client)
    assert out == "Traže AI asistenta koji odgovara građanima."
    call = client.calls[0]
    assert call["model"] == MODEL and call["output_config"] == {"effort": "low"}
    assert "fallbacks" not in call and "betas" not in call
    prompt = call["messages"][0]["content"]
    assert "Opis nabave: AI asistent" in prompt and "<p>" not in prompt and "x()" not in prompt


def test_refusal_or_empty_gives_none():
    assert summarize("<p>tekst</p>", FakeAnthropic(stop_reason="refusal")) is None
    assert summarize("<p>tekst</p>", FakeAnthropic(text="")) is None


def test_long_notice_is_capped():
    client = FakeAnthropic()
    summarize("<p>" + "riječ " * 50000 + "</p>", client)
    assert len(client.calls[0]["messages"][0]["content"]) < MAX_INPUT_CHARS + 1000
