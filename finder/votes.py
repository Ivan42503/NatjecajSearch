"""👍/👎 buttons under each tender and applying presses read with getUpdates."""

from datetime import datetime

from finder.state import State

ACTIONS = {"f": "+", "n": "-", "u": "0"}


def _link_row(url: str) -> list:
    return [{"text": "🔗 Otvori na EOJN", "url": url}]


def vote_buttons(url: str, key: str) -> list:
    return [_link_row(url), [{"text": "👍 Prati", "callback_data": f"f|{key}"},
                             {"text": "👎 Ne zanima", "callback_data": f"n|{key}"}]]


def voted_buttons(url: str, key: str, vote: str) -> list:
    label = "✅ Pratim · ↩ Poništi" if vote == "+" else "🚫 Ne zanima · ↩ Poništi"
    return [_link_row(url), [{"text": label, "callback_data": f"u|{key}"}]]


def handle_updates(state: State, updates: list[dict], chat_id: str, edit, answer, now: datetime) -> int:
    """`edit(message_id, buttons)` and `answer(callback_id, text)` talk to Telegram. Returns votes applied."""
    applied = 0
    for update in updates:
        state.update_offset = update["update_id"] + 1
        query = update.get("callback_query")
        if not query:
            continue
        message = query.get("message") or {}
        if str((message.get("chat") or {}).get("id")) != str(chat_id):
            continue
        action, _, key = (query.get("data") or "").partition("|")
        vote = ACTIONS.get(action)
        entry = state.set_vote(key, vote, now) if vote else None
        if entry is None:
            continue
        buttons = vote_buttons(entry["url"], key) if vote == "0" else voted_buttons(entry["url"], key, vote)
        edit(message["message_id"], buttons)
        answer(query["id"], "Spremljeno")
        applied += 1
    return applied
