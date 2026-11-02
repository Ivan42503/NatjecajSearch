"""What has already been sent — a JSON file the GitHub workflow commits back."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from finder.models import Tender, parse_date

KEEP_DAYS = 400
MAX_VOTES = 200  # owner votes, kept as taste examples for the Claude assessment


@dataclass
class State:
    initialized: bool = False
    last_run: datetime | None = None
    alert_sent: bool = False
    sent: dict[str, dict] = field(default_factory=dict)
    votes: list[dict] = field(default_factory=list)
    update_offset: int | None = None

    @classmethod
    def load(cls, path) -> "State":
        path = Path(path)
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            initialized=raw.get("initialized", False),
            last_run=parse_date(raw.get("last_run")),
            alert_sent=raw.get("alert_sent", False),
            sent=raw.get("sent", {}),
            votes=raw.get("votes", []),
            update_offset=raw.get("update_offset"),
        )

    def save(self, path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = {
            "initialized": self.initialized,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "alert_sent": self.alert_sent,
            "sent": self.sent,
            "votes": self.votes,
            "update_offset": self.update_offset,
        }
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

    def has_key(self, key: str) -> bool:
        return key in self.sent

    def mark_key(self, key: str, now: datetime, **extra) -> None:
        self.sent[key] = {"sent_at": now.isoformat(), **extra}

    def was_sent(self, kind: str, id: int) -> bool:
        return self.has_key(f"{kind}:{id}")

    def mark_sent(self, t: Tender, now: datetime, message_id: int | None = None) -> None:
        self.mark_key(f"{t.kind}:{t.id}", now, plan_item_id=t.plan_item_id, name=t.name, url=t.url,
                      body=t.contracting_body, value=t.estimated_value, message_id=message_id, followed=False)

    def mark_rejected(self, t: Tender, now: datetime) -> None:
        self.mark_key(f"rejected:{t.kind}:{t.id}", now)

    def was_rejected(self, kind: str, id: int) -> bool:
        return self.has_key(f"rejected:{kind}:{id}")

    def is_followed(self, key: str) -> bool:
        return bool(self.sent.get(key, {}).get("followed"))

    def set_vote(self, key: str, vote: str, now: datetime) -> dict | None:
        """vote: "+" follow, "-" not interested, "0" undo. Returns the sent entry, or None if unknown."""
        entry = self.sent.get(key)
        if entry is None:
            return None
        entry["followed"] = vote == "+"
        if vote == "+" and key.startswith("consultation:") and entry.get("plan_item_id") is not None:
            # 👍 on an early notice also follows its tender if that already arrived
            for other_key, other in self.sent.items():
                if other_key.startswith("tender:") and other.get("plan_item_id") == entry["plan_item_id"]:
                    other["followed"] = True
        self.votes = [v for v in self.votes if v["key"] != key]
        if vote in ("+", "-"):
            self.votes.append({"key": key, "vote": vote, "name": entry.get("name"), "body": entry.get("body"),
                               "value": entry.get("value"), "at": now.isoformat()})
            self.votes = self.votes[-MAX_VOTES:]
        return entry

    def followed_plan_item(self, plan_item_id: int | None) -> bool:
        entry = self.find_by_plan_item(plan_item_id)
        return bool(entry and entry.get("followed"))

    def find_by_plan_item(self, plan_item_id: int | None) -> dict | None:
        if plan_item_id is None:
            return None
        for key, entry in self.sent.items():
            if key.startswith("consultation:") and entry.get("plan_item_id") == plan_item_id:
                return entry
        return None

    def prune(self, now: datetime) -> None:
        cutoff = now - timedelta(days=KEEP_DAYS)
        self.sent = {k: v for k, v in self.sent.items() if parse_date(v["sent_at"]) >= cutoff}
