import time

import requests

SEND_PAUSE = 3  # Telegram allows ~20 messages/minute to a group


def send_message(token: str, chat_id: str, html: str, session=None, silent: bool = False) -> None:
    session = session or requests.Session()
    payload = {"chat_id": chat_id, "text": html, "parse_mode": "HTML", "disable_web_page_preview": True}
    if silent:
        payload["disable_notification"] = True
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
        return
    raise RuntimeError("Telegram: previše zahtjeva (429)")
