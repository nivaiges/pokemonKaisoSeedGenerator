from pathlib import Path

import pytest

from src.parser import GRASS_SLOT_RATES, parse

FIXTURE = Path(__file__).parent / "fixtures" / "log_sample_1.txt"


@pytest.fixture(scope="module")
def seed_data():
    return parse(FIXTURE)


def test_seed_id(seed_data):
    assert seed_data.seed_long == 163630130950696
    assert seed_data.seed_id == f"0x{163630130950696:X}"


def test_starters(seed_data):
    assert seed_data.starters == ["Tentacool", "Rufflet", "Glaceon"]


def test_route_19_grass_cave_present(seed_data):
    area = seed_data.areas["Route 19 Grass/Cave"]
    assert len(area.mons) == 12
    assert area.mons[0].name == "Garchomp"
    assert area.mons[1].name == "Weavile"


def test_route_19_garchomp_bst(seed_data):
    area = seed_data.areas["Route 19 Grass/Cave"]
    garchomp = area.mons[0]
    assert garchomp.bst == 163 + 22 + 231 + 81 + 63 + 41
    assert garchomp.rate == GRASS_SLOT_RATES[0]


def test_grass_cave_uses_bw2_slot_rates(seed_data):
    area = seed_data.areas["Route 19 Grass/Cave"]
    assert tuple(m.rate for m in area.mons) == GRASS_SLOT_RATES


def test_floccesy_ranch_first_occurrence_only(seed_data):
    area = seed_data.areas["Floccesy Ranch Grass/Cave"]
    assert area.mons[0].name == "Surskit"
    assert area.mons[0].bst == 22 + 92 + 19 + 38 + 67 + 32


def test_route_20_grass_cave_present(seed_data):
    area = seed_data.areas["Route 20 Grass/Cave"]
    assert area.mons[0].name == "Cascoon"
    assert area.mons[1].name == "Vanilluxe"


def test_route_20_doubles_grass_present(seed_data):
    area = seed_data.areas["Route 20 Doubles Grass"]
    assert len(area.mons) == 12
    assert area.mons[0].name == "Tyrogue"


def test_total_areas_parsed(seed_data):
    assert len(seed_data.areas) > 100, "log has hundreds of encounter sets"


def test_bst_table_has_starters(seed_data):
    for starter in seed_data.starters:
        assert starter in seed_data.bst_table, f"missing BST for {starter}"
    assert seed_data.bst_table["Bulbasaur"] == 38 + 64 + 49 + 50 + 54 + 62
