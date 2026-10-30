"""One polling pass: find new IT tenders on EOJN and send them to Telegram.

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
from finder.eojn import EojnClient
from finder.message import format_alert, format_change, format_tender
from finder.models import Tender, parse_date
from finder.pricing import suggest_price
from finder.state import State
from finder.telegram import send_message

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


def _summary(client, t: Tender, summarize) -> str | None:
    try:
        dms_id = client.notice_dms_id(t.id)
        return summarize(client.document_html(dms_id)) if dms_id else None
    except Exception:
        return None  # a message without a summary beats no message

def _send_tenders(client, state: State, stats: dict, send, now: datetime, since: datetime, save,
                  summarize) -> int:
    count = 0
    seen = set()
    for grid, kind in GRIDS:
        for row in client.iter_recent(grid, "NoticePublishDate", since):
            t = Tender.from_grid_row(row, kind)
            if (kind, t.id) in seen or state.was_sent(kind, t.id):
                continue
            seen.add((kind, t.id))
            if (t.deadline and t.deadline < now) or INVITE_ONLY in t.procedure:
                continue
            if (row.get("TenderStatus") or "").startswith(CLOSED_STATUS):
                continue
            verdict = classify(t.name, t.cpv)
            if not verdict.send:
                continue
            early = state.find_by_plan_item(t.plan_item_id) if kind == "tender" else None
            price = suggest_price(stats, t.cpv, t.estimated_value)
            summary = _summary(client, t, summarize) if summarize and kind == "tender" else None
            send(format_tender(t, verdict, None, price, now, early["url"] if early else None, summary),
                 silent=not verdict.favourite)
            state.mark_sent(t, now)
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
            if entry and not state.has_key(key):
                text = (row.get("ModificationDescription") or "")[:CHANGE_TEXT_MAX]
                send(format_change(entry["name"], entry["url"], text), silent=True)
                state.mark_key(key, now)
                save()
                count += 1
        elif short == "F01":
            key = f"pin:{row['Id']}"
            verdict = classify(row.get("TenderName") or "", "")
            if state.has_key(key) or not verdict.send:
                continue
            t = Tender(kind="pin", id=row.get("TenderId") or row["Id"], name=row.get("TenderName") or "",
                       contracting_body=row.get("ContractingBody") or "", estimated_value=None, cpv="",
                       cpv_label="", deadline=None, procedure="Prethodna informacijska obavijest",
                       published=parse_date(row.get("PublishDate")), plan_item_id=None)
            send(format_tender(t, verdict, None, None, now), silent=not verdict.favourite)
            state.mark_key(key, now, name=t.name, url=t.url)
            save()
            count += 1
    return count


def run_once(client, state: State, stats: dict, send, now: datetime, save=lambda: None, summarize=None) -> int:
    """`send(html, silent=False)` delivers one message; `save` runs after every sent message so a killed
    job doesn't resend them; `summarize(notice_html)` is the optional AI summary."""
    if not state.initialized or state.last_run is None:
        since = now - FIRST_RUN_LOOKBACK
    else:
        since = state.last_run - OVERLAP
    count = _send_tenders(client, state, stats, send, now, since, save, summarize)
    count += _send_notices(client, state, send, now, max(since, now - NOTICES_MAX_LOOKBACK), save)
    state.initialized = True
    state.last_run = now
    state.prune(now)
    return count


def preview(client, stats: dict, send, now: datetime, n: int = 2, summarize=None) -> int:
    """Send the newest `n` matching tenders as test messages, ignoring and not touching the state."""
    sent = []

    def limited(html, silent=False):
        send("TEST PORUKA\n" + html, silent=silent)
        sent.append(html)
        if len(sent) >= n:
            raise _Enough

    try:
        _send_tenders(client, State(), stats, limited, now, now - PREVIEW_LOOKBACK, lambda: None, summarize)
    except _Enough:
        pass
    return len(sent)


def croatian_now() -> datetime:
    # EOJN dates are Croatian local time without offset; GitHub runners run in UTC.
    return datetime.now(ZoneInfo("Europe/Zagreb")).replace(tzinfo=None, microsecond=0)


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

    if args.dry_run:
        sys.stdout.reconfigure(encoding="utf-8")
        send = lambda html: print(html, end="\n\n")
    else:
        token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            print("Nedostaju TELEGRAM_BOT_TOKEN i/ili TELEGRAM_CHAT_ID.", file=sys.stderr)
            return 2
        send = lambda html, silent=False: send_message(token, chat_id, html, silent=silent)
    summarize = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        from finder.summary import summarize as summarize_notice
        ai = anthropic.Anthropic()
        summarize = lambda notice_html: summarize_notice(notice_html, ai)

    if args.test:
        count = preview(EojnClient(), stats, send, croatian_now(), args.test, summarize)
        print(f"Poslano test poruka: {count}")
        return 0

    try:
        save = (lambda: None) if args.dry_run else (lambda: state.save(args.state))
        count = run_once(EojnClient(), state, stats, send, croatian_now(), save, summarize)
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
