from finder.pricing import band, build_stats, suggest_price


def test_build_stats_filters_and_groups():
    pairs = [("72262000", 50000, 40000)] * 10 + [("72262000", 50000, 1000), ("72262000", 0, 5)]
    s = build_stats(pairs)
    assert s["72262|30k-150k"] == {"n": 10, "median": 0.8, "p25": 0.8, "p75": 0.8}
    assert s["722|30k-150k"]["n"] == 10
    assert s["IT|30k-150k"]["n"] == 10 and s["IT|all"]["n"] == 10


def test_build_stats_quartiles():
    pairs = [("72262000", 100000, v) for v in (60000, 70000, 80000, 90000, 100000)]
    assert build_stats(pairs)["72262|30k-150k"] == {"n": 5, "median": 0.8, "p25": 0.7, "p75": 0.9}


def test_bands():
    assert band(29999) == "<30k" and band(30000) == "30k-150k" and band(150001) == ">150k"


def test_suggest_uses_most_specific_group_with_10():
    stats = {"72262|30k-150k": {"n": 9, "median": 0.7, "p25": 0.6, "p75": 0.8},
             "722|30k-150k": {"n": 40, "median": 0.84, "p25": 0.71, "p75": 0.95}}
    p = suggest_price(stats, "72262000", 50000)
    assert p.amount == 42000 and p.n == 40 and p.median == 0.84
    assert p.group_desc == "CPV 722…, 30–150 tis. €"


def test_suggest_falls_back_to_all_it():
    stats = {"IT|all": {"n": 500, "median": 0.9, "p25": 0.8, "p75": 0.97}}
    p = suggest_price(stats, "48190000", 26400)
    assert p.amount == 23800 and p.group_desc == "svi IT poslovi"


def test_suggest_none_without_value_or_data():
    assert suggest_price({}, "72262000", 50000) is None
    assert suggest_price({"IT|all": {"n": 99, "median": .8, "p25": .7, "p75": .9}}, "72262000", None) is None
