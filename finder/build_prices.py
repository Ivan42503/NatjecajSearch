"""Rebuild data/price_stats.json from EOJN's public contract register.

Usage: python -m finder.build_prices [--years 3] [--out data/price_stats.json]
"""

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

from finder.eojn import EojnClient
from finder.pricing import build_stats

IT_CPV_FILTER = [["Cpv", "startswith", "72"], "or", ["Cpv", "startswith", "48"]]
LOOKUP_BATCH = 50


def _id_filter(ids: list[int]) -> list:
    flt: list = []
    for i in ids:
        flt += [["Id", "=", i], "or"]
    return flt[:-1]


def collect_awards(client: EojnClient, since: datetime) -> dict[int, tuple[str, float]]:
    """TenderId → (cpv8, summed awarded value without VAT); lots of one tender are summed."""
    awards: dict[int, tuple[str, float]] = {}
    for row in client.iter_recent("VContractRegisterPublic", "ContractDate", since, filter=IT_CPV_FILTER):
        tender_id, value = row.get("TenderId"), row.get("TotalValue")
        if not tender_id or not value or row.get("IsUponFA") or row.get("IsReversed"):
            continue
        cpv, total = awards.get(tender_id, ((row.get("Cpv") or "")[:8], 0.0))
        awards[tender_id] = (cpv, total + value)
    return awards


def lookup_estimates(client: EojnClient, tender_ids: list[int]) -> dict[int, float]:
    estimates: dict[int, float] = {}
    for grid in ("TendersAll", "TendersSimple"):
        missing = [i for i in tender_ids if i not in estimates]
        for start in range(0, len(missing), LOOKUP_BATCH):
            batch = missing[start:start + LOOKUP_BATCH]
            for row in client.grid(grid, filter=_id_filter(batch), take=LOOKUP_BATCH):
                if row.get("EstimatedValue"):
                    estimates[row["Id"]] = row["EstimatedValue"]
    return estimates


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, default=3)
    parser.add_argument("--out", default="data/price_stats.json")
    args = parser.parse_args(argv)

    client = EojnClient(delay=3.0)  # hundreds of requests — stay well under EOJN rate limit
    awards = collect_awards(client, datetime.now() - timedelta(days=365 * args.years))
    estimates = lookup_estimates(client, sorted(awards))
    pairs = [(cpv, estimates[tid], value) for tid, (cpv, value) in awards.items() if tid in estimates]
    stats = build_stats(pairs)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"built": datetime.now().isoformat(timespec="seconds"), "groups": stats},
                              ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"ugovora: {len(awards)}, spojeno s procjenom: {len(pairs)}, IT|all: {stats.get('IT|all')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
