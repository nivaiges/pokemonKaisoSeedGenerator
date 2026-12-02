"""Load and validate config files."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


@dataclass(frozen=True)
class Config:
    carry: frozenset[str]
    pivots: tuple[str, ...]
    min_total_score: float
    min_floor: float
    bst_threshold: int
    bst_ceiling: int


def load(config_dir: Path = CONFIG_DIR) -> Config:
    carry_raw = json.loads((config_dir / "carry.json").read_text())
    pivots_raw = json.loads((config_dir / "pivots.json").read_text())
    thresh_raw = json.loads((config_dir / "thresholds.json").read_text())
    return Config(
        carry=frozenset(carry_raw["mons"]),
        pivots=tuple(pivots_raw["areas"]),
        min_total_score=float(thresh_raw["min_total_score"]),
        min_floor=float(thresh_raw["min_floor"]),
        bst_threshold=int(thresh_raw["bst_threshold"]),
        bst_ceiling=int(thresh_raw.get("bst_ceiling", 10**9)),
    )
