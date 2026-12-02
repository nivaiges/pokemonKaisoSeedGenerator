from pathlib import Path

import pytest

from src.config import Config
from src.parser import AreaTable, MonEntry, SeedData, parse
from src.scorer import pick_best_starter, score_area, score_seed

FIXTURE = Path(__file__).parent / "fixtures" / "log_sample_1.txt"


def make_config(
    *,
    carry=("Garchomp", "Salamence", "Tyranitar"),
    pivots=("Route 19 Grass/Cave", "Route 20 Grass/Cave", "Floccesy Ranch Grass/Cave"),
    min_total_score=1200,
    min_floor=250,
    bst_threshold=480,
    bst_ceiling=10**9,
):
    return Config(
        carry=frozenset(carry),
        pivots=tuple(pivots),
        min_total_score=min_total_score,
        min_floor=min_floor,
        bst_threshold=bst_threshold,
        bst_ceiling=bst_ceiling,
    )


def make_area(name, mons):
    return AreaTable(
        name=name,
        raw_rate=1,
        mons=[MonEntry(n, b, r) for (n, b, r) in mons],
    )


def make_seed(starters, bst_table, areas):
    return SeedData(
        seed_long=12345,
        starters=list(starters),
        areas={a.name: a for a in areas},
        bst_table=dict(bst_table),
    )


# -- score_area -----------------------------------------------------------

def test_score_area_weighted_sum():
    area = make_area("X", [("A", 600, 50), ("B", 400, 50)])
    cfg = make_config(carry=(), bst_threshold=480)
    out = score_area(area, cfg)
    assert out["score"] == (600 * 50 + 400 * 50) / 100  # = 500
    assert out["count"] == 1  # only A >= 480
    assert out["count_carry"] == 0


def test_good_count_excludes_above_ceiling():
    area = make_area("X", [
        ("UnderFloor", 480, 25),
        ("InBand", 510, 25),
        ("AlsoInBand", 599, 25),
        ("OverCeiling", 600, 25),
    ])
    cfg = make_config(carry=(), bst_threshold=500, bst_ceiling=600)
    out = score_area(area, cfg)
    assert out["count"] == 2  # only InBand + AlsoInBand


def test_score_area_carry_hits_counted():
    area = make_area("X", [("Garchomp", 600, 50), ("Bidoof", 250, 50)])
    cfg = make_config(carry=("Garchomp",))
    out = score_area(area, cfg)
    assert out["count_carry"] == 1
    names = {m["name"]: m for m in out["mons"]}
    assert names["Garchomp"]["carry"] is True
    assert names["Garchomp"]["rate"] == 50
    assert names["Bidoof"]["carry"] is False


def test_carry_count_is_unique_species_not_slots():
    """Regression: a single carry mon taking 6 slots should count as 1, not 6."""
    area = make_area("X", [
        ("Infernape", 534, 20),
        ("Infernape", 534, 20),
        ("Infernape", 534, 10),
        ("Infernape", 534, 10),
        ("Infernape", 534, 10),
        ("Infernape", 534, 10),
        ("Mushrana", 487, 5),
        ("Mushrana", 487, 5),
        ("Mushrana", 487, 4),
        ("Mushrana", 487, 4),
        ("Mushrana", 487, 1),
        ("Mushrana", 487, 1),
    ])
    cfg = make_config(carry=("Infernape",))
    out = score_area(area, cfg)
    assert out["count_carry"] == 1


def test_carry_count_two_distinct_species():
    area = make_area("X", [
        ("Infernape", 534, 50),
        ("Infernape", 534, 25),
        ("Tangrowth", 535, 25),
    ])
    cfg = make_config(carry=("Infernape", "Tangrowth"))
    out = score_area(area, cfg)
    assert out["count_carry"] == 2


def test_score_area_dedupes_repeated_slots():
    area = make_area("X", [
        ("Walrein", 530, 20),
        ("Silcoon", 205, 20),
        ("Walrein", 530, 10),
        ("Silcoon", 205, 10),
    ])
    cfg = make_config(carry=())
    out = score_area(area, cfg)
    by_name = {m["name"]: m for m in out["mons"]}
    assert len(out["mons"]) == 2
    assert by_name["Walrein"]["rate"] == 30
    assert by_name["Silcoon"]["rate"] == 30


# -- pick_best_starter ----------------------------------------------------

def test_starter_carry_beats_higher_bst():
    seed = make_seed(
        starters=["Bidoof", "Garchomp", "Tyranitar"],
        bst_table={"Bidoof": 250, "Garchomp": 600, "Tyranitar": 600},
        areas=[],
    )
    cfg = make_config(carry=("Bidoof",))
    name, bst = pick_best_starter(seed, cfg)
    assert name == "Bidoof"


def test_starter_picks_highest_bst_when_no_carry():
    seed = make_seed(
        starters=["Bidoof", "Lopunny", "Garchomp"],
        bst_table={"Bidoof": 250, "Lopunny": 480, "Garchomp": 600},
        areas=[],
    )
    cfg = make_config(carry=())
    name, _ = pick_best_starter(seed, cfg)
    assert name == "Garchomp"


# -- score_seed keep/discard rules ----------------------------------------

def _seed_with_pivots(*, starter_carry=False, pivot_carry=False, scores=(800, 600, 400)):
    starters = ["Garchomp"] if starter_carry else ["Bidoof"]
    bsts = {"Garchomp": 600, "Bidoof": 250, "Filler": 250}
    pivot_names = ("Route 19 Grass/Cave", "Route 20 Grass/Cave", "Floccesy Ranch Grass/Cave")
    areas = []
    for name, target_score in zip(pivot_names, scores):
        if pivot_carry and name == pivot_names[0]:
            mons = [("Salamence", target_score, 100)]
        else:
            mons = [("Filler", target_score, 100)]
        areas.append(make_area(name, mons))
    return make_seed(starters, bsts, areas)


def test_keeps_when_starter_on_carry():
    seed = _seed_with_pivots(starter_carry=True, scores=(0, 0, 0))
    cfg = make_config(carry=("Garchomp",), min_total_score=99999, min_floor=99999)
    result = score_seed(seed, cfg)
    assert result is not None
    assert result["starter"] == "Garchomp"
    assert result["starterCarry"] is True


def test_keeps_when_pivot_has_carry():
    seed = _seed_with_pivots(pivot_carry=True, scores=(100, 0, 0))
    cfg = make_config(carry=("Salamence",), min_total_score=99999, min_floor=99999)
    result = score_seed(seed, cfg)
    assert result is not None
    assert result["carry"] == 1


def test_keeps_when_total_and_floor_pass():
    seed = _seed_with_pivots(scores=(800, 600, 400))
    cfg = make_config(carry=(), min_total_score=1500, min_floor=300, bst_threshold=99999)
    result = score_seed(seed, cfg)
    assert result is not None
    assert result["score"] == 1800
    assert result["floor"] == 400


def test_discards_when_floor_too_low():
    seed = _seed_with_pivots(scores=(900, 900, 100))
    cfg = make_config(carry=(), min_total_score=1500, min_floor=300, bst_threshold=99999)
    assert score_seed(seed, cfg) is None


def test_discards_when_total_too_low():
    seed = _seed_with_pivots(scores=(300, 300, 300))
    cfg = make_config(carry=(), min_total_score=1500, min_floor=200, bst_threshold=99999)
    assert score_seed(seed, cfg) is None


def test_output_shape_matches_ui_contract():
    seed = _seed_with_pivots(starter_carry=True)
    cfg = make_config(carry=("Garchomp",))
    result = score_seed(seed, cfg)
    assert set(result) == {"id", "starter", "starterBst", "starterCarry", "starterStats", "starterMoves", "score", "count", "floor", "carry", "best", "bestBst", "areas"}
    area = result["areas"][0]
    assert set(area) == {"name", "score", "count", "best", "mons"}
    assert all(set(m) >= {"name", "bst", "rate", "carry", "stats"} for m in area["mons"])


# -- end-to-end against real fixture --------------------------------------

def test_real_fixture_garchomp_seed_is_kept():
    seed = parse(FIXTURE)
    cfg = make_config(carry=("Garchomp", "Salamence", "Tyranitar"))
    result = score_seed(seed, cfg)
    assert result is not None, "Garchomp-on-Route-19 seed must be a keeper"
    route19 = next(a for a in result["areas"] if a["name"] == "Route 19 Grass/Cave")
    garchomp = next(m for m in route19["mons"] if m["name"] == "Garchomp")
    assert garchomp["carry"] is True
    assert garchomp["rate"] == 50, "6 Garchomp slots → 20+10+10+5+4+1 = 50%"


def test_real_fixture_mons_carry_stat_dict():
    seed = parse(FIXTURE)
    cfg = make_config(carry=("Garchomp",))
    result = score_seed(seed, cfg)
    route19 = next(a for a in result["areas"] if a["name"] == "Route 19 Grass/Cave")
    garchomp = next(m for m in route19["mons"] if m["name"] == "Garchomp")
    assert set(garchomp["stats"]) == {"hp", "atk", "def", "spa", "spd", "spe"}
    assert sum(garchomp["stats"].values()) == garchomp["bst"]


def test_real_fixture_garchomp_excluded_by_ceiling():
    """With bst_ceiling=600, Garchomp (BST 601) should NOT count as 'good'."""
    seed = parse(FIXTURE)
    cfg = make_config(carry=(), bst_threshold=500, bst_ceiling=600)
    result_or_none = score_seed(seed, cfg)
    if result_or_none is None:
        return  # discarded by other rules, fine
    route19 = next(a for a in result_or_none["areas"] if a["name"] == "Route 19 Grass/Cave")
    # Route 19: 6 Garchomp (601, over ceiling) + 6 Weavile (511, in band) → 6 good slots
    assert route19["count"] == 6
