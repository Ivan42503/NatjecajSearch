import time

import requests

SEND_PAUSE = 3  # Telegram allows ~20 messages/minute to a group


def send_message(token: str, chat_id: str, html: str, session=None, silent: bool = False,
                 buttons: list | None = None) -> int | None:
    session = session or requests.Session()
    payload = {"chat_id": chat_id, "text": html, "parse_mode": "HTML", "disable_web_page_preview": True}
    if silent:
        payload["disable_notification"] = True
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for attempt in range(2):
        resp = session.post(url, json=payload, timeout=30)
        body = resp.json()
        if resp.status_code == 429 and attempt == 0:
            time.sleep(body.get("parameters", {}).get("retry_after", 30))
            continue
        if resp.status_code != 200 or not body.get("ok"):
            raise RuntimeError(f"Telegram: {body.get('description', resp.status_code)}")
        time.sleep(SEND_PAUSE)
        return (body.get("result") or {}).get("message_id")
    raise RuntimeError("Telegram: previše zahtjeva (429)")


def _call(token: str, method: str, payload: dict, session=None):
    session = session or requests.Session()
    resp = session.post(f"https://api.telegram.org/bot{token}/{method}", json=payload, timeout=30)
    body = resp.json()
    if resp.status_code != 200 or not body.get("ok"):
        raise RuntimeError(f"Telegram: {body.get('description', resp.status_code)}")
    return body.get("result")


def get_updates(token: str, offset: int | None, session=None) -> list[dict]:
    """Button presses since `offset`; passing the next offset confirms the earlier ones to Telegram."""
    return _call(token, "getUpdates", {"offset": offset, "timeout": 0, "allowed_updates": ["callback_query"]},
                 session) or []


def edit_buttons(token: str, chat_id: str, message_id: int, buttons: list, session=None) -> None:
    payload = {"chat_id": chat_id, "message_id": message_id, "reply_markup": {"inline_keyboard": buttons}}
    try:
        _call(token, "editMessageReplyMarkup", payload, session)
    except RuntimeError as exc:
        if "not modified" not in str(exc):
            raise


def answer_callback(token: str, callback_id: str, text: str, session=None) -> None:
    try:
        _call(token, "answerCallbackQuery", {"callback_query_id": callback_id, "text": text}, session)
    except Exception:
        pass  # queries expire after a short while; the bot only wakes up hourly
