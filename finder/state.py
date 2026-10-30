"""What has already been sent — a JSON file the GitHub workflow commits back."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from finder.models import Tender, parse_date

KEEP_DAYS = 400


@dataclass
class State:
    initialized: bool = False
    last_run: datetime | None = None
    alert_sent: bool = False
    sent: dict[str, dict] = field(default_factory=dict)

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
        )

    def save(self, path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = {
            "initialized": self.initialized,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "alert_sent": self.alert_sent,
            "sent": self.sent,
        }
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

    def has_key(self, key: str) -> bool:
        return key in self.sent

    def mark_key(self, key: str, now: datetime, **extra) -> None:
        self.sent[key] = {"sent_at": now.isoformat(), **extra}

    def was_sent(self, kind: str, id: int) -> bool:
        return self.has_key(f"{kind}:{id}")

    def mark_sent(self, t: Tender, now: datetime) -> None:
        self.mark_key(f"{t.kind}:{t.id}", now, plan_item_id=t.plan_item_id, name=t.name, url=t.url)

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
