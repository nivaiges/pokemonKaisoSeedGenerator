"""Pure scoring logic. Given SeedData + Config, decide keep/discard and
build the JSON-ready dict the UI consumes."""
from __future__ import annotations

from typing import Optional

from src.config import Config
from src.parser import AreaTable, MonEntry, SeedData


def score_seed(seed: SeedData, config: Config) -> Optional[dict]:
    starter_name, starter_bst = pick_best_starter(seed, config)
    starter_carry = starter_name in config.carry

    pivot_areas = [
        seed.areas[name] for name in config.pivots if name in seed.areas
    ]
    scored_areas = [score_area(a, config) for a in pivot_areas]

    total = sum(a["score"] for a in scored_areas)
    floor = min((a["score"] for a in scored_areas), default=0.0)
    total_carry = sum(a["count_carry"] for a in scored_areas)
    total_good = sum(a["count"] for a in scored_areas)

    bests = [a["best"] for a in scored_areas if a["best"]]
    best_overall = max(bests, key=lambda b: b["bst"], default=None)

    keep = (
        starter_carry
        or total_carry > 0
        or (total >= config.min_total_score and floor >= config.min_floor)
    )
    if not keep:
        return None

    starter_moves = [
        {"level": lvl, "name": name}
        for lvl, name in seed.movesets.get(starter_name, [])
    ]

    return {
        "id": seed.seed_id,
        "starter": starter_name,
        "starterBst": starter_bst,
        "starterCarry": starter_carry,
        "starterStats": dict(seed.stats_table.get(starter_name, {})),
        "starterMoves": starter_moves,
        "score": round(total),
        "count": total_good,
        "floor": round(floor),
        "carry": total_carry,
        "best": best_overall,
        "bestBst": best_overall["bst"] if best_overall else 0,
        "areas": [_strip_internals(a) for a in scored_areas],
    }


def pick_best_starter(seed: SeedData, config: Config) -> tuple[str, int]:
    if not seed.starters:
        return ("Unknown", 0)

    def rank(name: str) -> tuple[int, int]:
        return (1 if name in config.carry else 0, seed.bst_table.get(name, 0))

    best = max(seed.starters, key=rank)
    return (best, seed.bst_table.get(best, 0))


def score_area(area: AreaTable, config: Config) -> dict:
    score = sum(m.bst * m.rate for m in area.mons) / 100.0
    in_band = [m for m in area.mons if config.bst_threshold <= m.bst < config.bst_ceiling]
    best = max(in_band, key=lambda m: m.bst, default=None)
    # Count UNIQUE carry species per area, not slot count. A 6-slot Infernape
    # is still just one carry hit — the player only rolls one starting mon.
    carry = len({m.name for m in area.mons if m.name in config.carry})
    return {
        "name": area.name,
        "score": score,
        "count": len(in_band),
        "count_carry": carry,
        "best": {"name": best.name, "bst": best.bst} if best else None,
        "mons": _dedupe_for_display(area.mons, config.carry),
    }


def _dedupe_for_display(mons, carry: frozenset[str]) -> list:
    """Combine slots for the same species into one row, summing rates.
    Output mons are objects (not tuples) so the UI can render stat breakdowns."""
    by_name: dict[str, dict] = {}
    for m in mons:
        if m.name in by_name:
            by_name[m.name]["rate"] += m.rate
        else:
            by_name[m.name] = {
                "name": m.name,
                "bst": m.bst,
                "rate": m.rate,
                "carry": m.name in carry,
                "stats": dict(m.stats),
            }
    return sorted(by_name.values(), key=lambda r: -r["rate"])


def _strip_internals(area: dict) -> dict:
    return {
        "name": area["name"],
        "score": round(area["score"]),
        "count": area["count"],
        "best": area["best"],
        "mons": area["mons"],
    }
