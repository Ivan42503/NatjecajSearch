from datetime import datetime

from finder.build_prices import _id_filter, collect_awards, lookup_estimates


class FakeClient:
    def __init__(self, contracts=(), grids=None):
        self.contracts = list(contracts)
        self.grids = grids or {}
        self.calls = []

    def iter_recent(self, name, date_field, since, filter=None):
        return iter(self.contracts)

    def grid(self, name, filter=None, take=100, **kw):
        self.calls.append((name, filter))
        wanted = {f[2] for f in filter if isinstance(f, list)}
        return [r for r in self.grids.get(name, []) if r["Id"] in wanted]


def test_id_filter_joins_with_or():
    assert _id_filter([1, 2]) == [["Id", "=", 1], "or", ["Id", "=", 2]]


def test_collect_awards_sums_lots_and_skips_framework_and_reversed():
    contracts = [
        {"TenderId": 1, "Cpv": "72262000 - x", "TotalValue": 10000},
        {"TenderId": 1, "Cpv": "72262000 - x", "TotalValue": 5000},
        {"TenderId": 2, "Cpv": "72262000 - x", "TotalValue": 9000, "IsUponFA": True},
        {"TenderId": 3, "Cpv": "72262000 - x", "TotalValue": 9000, "IsReversed": True},
        {"TenderId": None, "Cpv": "72262000 - x", "TotalValue": 9000},
    ]
    assert collect_awards(FakeClient(contracts), datetime(2026, 1, 1)) == {1: ("72262000", 15000)}


def test_lookup_estimates_falls_back_to_simple_grid():
    client = FakeClient(grids={"TendersAll": [{"Id": 1, "EstimatedValue": 50000.0}],
                               "TendersSimple": [{"Id": 2, "EstimatedValue": 20000.0}]})
    assert lookup_estimates(client, [1, 2]) == {1: 50000.0, 2: 20000.0}
    assert client.calls[1] == ("TendersSimple", [["Id", "=", 2]])
