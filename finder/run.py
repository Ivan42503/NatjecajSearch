"""One polling pass: apply button votes, find new IT tenders on EOJN and send them to Telegram.

Usage: python -m finder.run [--dry-run] [--test N] [--state data/state.json] [--prices data/price_stats.json]
"""

import argparse
import json
import os
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from finder.classify import classify
from finder.decide import decide, needs_assessment
from finder.eojn import EojnClient
from finder.message import format_alert, format_change, format_tender
from finder.models import Tender, parse_date
from finder.pricing import suggest_price
from finder.state import State
from finder.telegram import answer_callback, edit_buttons, get_updates, send_message
from finder.votes import handle_updates, vote_buttons

GRIDS = [("TendersAll", "tender"), ("TendersSimple", "tender"), ("PriorConsultationsAll", "consultation")]
FIRST_RUN_LOOKBACK = timedelta(days=120)  # open procedures can run long after publication
NOTICES_MAX_LOOKBACK = timedelta(days=30)  # ~400 notices/day; changes only matter for tenders we sent
OVERLAP = timedelta(hours=6)  # EOJN sometimes publishes with a delay
INVITE_ONLY = "pozivom odabranim"  # closed simple procurement — not open to us
CLOSED_STATUS = ("Završen", "Poništen", "Obustavljen")  # old procedures often have no deadline
CHANGE_TEXT_MAX = 600
PREVIEW_LOOKBACK = timedelta(days=30)


class _Enough(Exception):
    pass


def _assess(client, t: Tender, assess, votes: list[dict]):
    try:
        dms_id = client.notice_dms_id(t.id)
        return assess(client.document_html(dms_id), t, votes) if dms_id else None
    except Exception:
        traceback.print_exc()
        return None  # rules alone decide; a message without a score beats no message


def _send_tenders(client, state: State, stats: dict, send, now: datetime, since: datetime, save, assess) -> int:
    count = 0
    seen = set()
    for grid, kind in GRIDS:
        for row in client.iter_recent(grid, "NoticePublishDate", since):
            t = Tender.from_grid_row(row, kind)
            if (kind, t.id) in seen or state.was_sent(kind, t.id) or state.was_rejected(kind, t.id):
                continue
            seen.add((kind, t.id))
            if (t.deadline and t.deadline < now) or INVITE_ONLY in t.procedure:
                continue
            if (row.get("TenderStatus") or "").startswith(CLOSED_STATUS):
                continue
            verdict = classify(t.name, t.cpv)
            if not verdict.send:
                continue
            a = _assess(client, t, assess, state.votes) if assess and needs_assessment(t, verdict) else None
            d = decide(t, verdict, a, now)
            if not d.send:
                state.mark_rejected(t, now)
                save()
                continue
            early = state.find_by_plan_item(t.plan_item_id) if kind == "tender" else None
            price = suggest_price(stats, t.cpv, d.value)
            key = f"{kind}:{t.id}"
            message_id = send(format_tender(t, verdict, d, price, now, early["url"] if early else None),
                              silent=not (d.urgent or verdict.favourite), buttons=vote_buttons(t.url, key))
            state.mark_sent(t, now, message_id)
            if kind == "tender" and state.followed_plan_item(t.plan_item_id):
                state.sent[key]["followed"] = True
            save()
            count += 1
    return count


def _send_notices(client, state: State, send, now: datetime, since: datetime, save) -> int:
    count = 0
    for row in client.iter_recent("TenderNotices", "PublishDate", since):
        short = (row.get("DocumentTypeShortName") or "").strip()
        if short.startswith("F14"):
            key = f"change:{row['Id']}"
            entry = state.sent.get(f"tender:{row.get('TenderId')}")
            if not entry or state.has_key(key):
                continue
            if entry.get("followed"):
                text = (row.get("ModificationDescription") or "")[:CHANGE_TEXT_MAX]
                send(format_change(entry["name"], text), silent=True,
                     buttons=[[{"text": "🔗 Otvori na EOJN", "url": entry["url"]}]])
                count += 1
            state.mark_key(key, now)  # changes before a 👍 are never sent later
            save()
        elif short == "F01":
            key = f"pin:{row['Id']}"
            verdict = classify(row.get("TenderName") or "", "")
            if state.has_key(key) or not verdict.send:
                continue
            t = Tender(kind="pin", id=row.get("TenderId") or row["Id"], name=row.get("TenderName") or "",
                       contracting_body=row.get("ContractingBody") or "", estimated_value=None, cpv="",
                       cpv_label="", deadline=None, procedure="Prethodna informacijska obavijest",
                       published=parse_date(row.get("PublishDate")), plan_item_id=None)
            d = decide(t, verdict, None, now)
            if not d.send:
                continue
            message_id = send(format_tender(t, verdict, d, None, now), silent=not verdict.favourite,
                              buttons=vote_buttons(t.url, key))
            state.mark_key(key, now, name=t.name, url=t.url, body=t.contracting_body, value=None,
                           message_id=message_id, followed=False)
            save()
            count += 1
    return count


def run_once(client, state: State, stats: dict, send, now: datetime, save=lambda: None, assess=None) -> int:
    """`send(html, silent=False, buttons=None)` delivers one message and returns its id; `save` runs after every
    state change so a killed job doesn't resend; `assess(notice_html, tender, votes)` is the optional Claude step."""
    if not state.initialized or state.last_run is None:
        since = now - FIRST_RUN_LOOKBACK
    else:
        since = state.last_run - OVERLAP
    count = _send_tenders(client, state, stats, send, now, since, save, assess)
    count += _send_notices(client, state, send, now, max(since, now - NOTICES_MAX_LOOKBACK), save)
    state.initialized = True
    state.last_run = now
    state.prune(now)
    return count


def preview(client, stats: dict, send, now: datetime, n: int = 2, assess=None) -> int:
    """Send the newest `n` matching tenders as test messages, ignoring and not touching the state."""
    sent = []

    def limited(html, silent=False, buttons=None):
        message_id = send("TEST PORUKA\n" + html, silent=silent, buttons=buttons)
        sent.append(html)
        if len(sent) >= n:
            raise _Enough
        return message_id

    try:
        _send_tenders(client, State(), stats, limited, now, now - PREVIEW_LOOKBACK, lambda: None, assess)
    except _Enough:
        pass
    return len(sent)


def croatian_now() -> datetime:
    # EOJN dates are Croatian local time without offset; GitHub runners run in UTC.
    return datetime.now(ZoneInfo("Europe/Zagreb")).replace(tzinfo=None, microsecond=0)


def _apply_votes(state: State, token: str, chat_id: str, now: datetime) -> None:
    def edit(message_id, buttons):
        try:
            edit_buttons(token, chat_id, message_id, buttons)
        except Exception:
            traceback.print_exc()  # the vote is saved even if the message can't be updated

    try:
        updates = get_updates(token, state.update_offset)
        count = handle_updates(state, updates, chat_id, edit, lambda cid, text: answer_callback(token, cid, text), now)
        print(f"Primijenjeno glasova: {count}")
    except Exception:
        traceback.print_exc()  # votes wait for the next run; sending tenders matters more


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="ispiši poruke umjesto slanja, ne spremaj stanje")
    parser.add_argument("--test", type=int, metavar="N", help="pošalji zadnjih N natječaja kao test, bez pamćenja")
    parser.add_argument("--state", default="data/state.json")
    parser.add_argument("--prices", default="data/price_stats.json")
    args = parser.parse_args(argv)

    state = State.load(args.state)
    prices = Path(args.prices)
    stats = json.loads(prices.read_text(encoding="utf-8"))["groups"] if prices.exists() else {}

    token = chat_id = None
    if args.dry_run:
        sys.stdout.reconfigure(encoding="utf-8")
        send = lambda html, silent=False, buttons=None: print(html, end="\n\n")
    else:
        token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            print("Nedostaju TELEGRAM_BOT_TOKEN i/ili TELEGRAM_CHAT_ID.", file=sys.stderr)
            return 2
        send = lambda html, silent=False, buttons=None: send_message(token, chat_id, html, silent=silent,
                                                                     buttons=buttons)
    assess = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        from finder.assess import assess as assess_notice
        ai = anthropic.Anthropic()
        assess = lambda notice_html, t, votes: assess_notice(notice_html, t.name, t.contracting_body,
                                                             t.estimated_value, votes, ai)

    if args.test:
        count = preview(EojnClient(), stats, send, croatian_now(), args.test, assess)
        print(f"Poslano test poruka: {count}")
        return 0

    now = croatian_now()
    save = (lambda: None) if args.dry_run else (lambda: state.save(args.state))
    if not args.dry_run:
        _apply_votes(state, token, chat_id, now)
        save()
    try:
        count = run_once(EojnClient(), state, stats, send, now, save, assess)
    except Exception as exc:
        traceback.print_exc()
        if args.dry_run:
            return 1
        if not state.alert_sent:
            try:
                send(format_alert(str(exc)))
                state.alert_sent = True
            except Exception:
                traceback.print_exc()
        state.save(args.state)  # keep what was sent before the failure
        return 1

    state.alert_sent = False
    if not args.dry_run:
        state.save(args.state)
    print(f"Poslano poruka: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
