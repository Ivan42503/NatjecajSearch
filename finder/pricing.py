"""Market-based bid suggestion: how far below the estimate similar IT contracts were won."""

import statistics
from dataclasses import dataclass

MIN_GROUP_SIZE = 10
RATIO_RANGE = (0.2, 1.5)  # outside this, the pair is almost certainly a data error
BAND_DESC = {"<30k": "do 30 tis. €", "30k-150k": "30–150 tis. €", ">150k": "iznad 150 tis. €"}


@dataclass
class PriceSuggestion:
    amount: float
    median: float
    p25: float
    p75: float
    n: int
    group_desc: str


def band(estimated: float) -> str:
    if estimated < 30_000:
        return "<30k"
    if estimated <= 150_000:
        return "30k-150k"
    return ">150k"


def _summary(ratios: list[float]) -> dict:
    if len(ratios) == 1:
        q1 = q2 = q3 = ratios[0]
    else:
        q1, q2, q3 = statistics.quantiles(ratios, n=4, method="inclusive")
    return {"n": len(ratios), "median": round(q2, 3), "p25": round(q1, 3), "p75": round(q3, 3)}


def build_stats(pairs: list[tuple[str, float, float]]) -> dict:
    """pairs: (cpv8, estimated value, awarded value) → {group: {n, median, p25, p75}}."""
    groups: dict[str, list[float]] = {}
    for cpv, estimated, awarded in pairs:
        if not estimated or estimated <= 0:
            continue
        ratio = awarded / estimated
        if not RATIO_RANGE[0] <= ratio <= RATIO_RANGE[1]:
            continue
        b = band(estimated)
        for key in (f"{cpv[:5]}|{b}", f"{cpv[:3]}|{b}", f"IT|{b}", "IT|all"):
            groups.setdefault(key, []).append(ratio)
    return {key: _summary(sorted(ratios)) for key, ratios in groups.items()}


def suggest_price(stats: dict, cpv: str, estimated: float | None) -> PriceSuggestion | None:
    if not estimated:
        return None
    b = band(estimated)
    candidates = [
        (f"{cpv[:5]}|{b}", f"CPV {cpv[:5]}…, {BAND_DESC[b]}"),
        (f"{cpv[:3]}|{b}", f"CPV {cpv[:3]}…, {BAND_DESC[b]}"),
        (f"IT|{b}", f"IT poslovi, {BAND_DESC[b]}"),
        ("IT|all", "svi IT poslovi"),
    ]
    for key, desc in candidates:
        group = stats.get(key)
        if group and group["n"] >= MIN_GROUP_SIZE:
            return PriceSuggestion(
                amount=round(estimated * group["median"], -2),
                median=group["median"], p25=group["p25"], p75=group["p75"],
                n=group["n"], group_desc=desc,
            )
    return None
