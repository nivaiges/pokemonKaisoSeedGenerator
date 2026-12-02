"""Parse a UPR-ZX log file into structured SeedData."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

GRASS_SLOT_RATES = (20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1)

_SEED_RE = re.compile(r"^Random Seed:\s*(\d+)\s*$", re.MULTILINE)
_STARTER_RE = re.compile(r"^Set starter \d+ to (.+?)\s*$", re.MULTILINE)
_SET_HEADER_RE = re.compile(r"^Set #(\d+) - (.+?) \(rate=(\d+)\)\s*$")
_MON_ROW_RE = re.compile(
    r"^(\S+(?:\s\S+)*?)\s+Lv[s]?\s*\d+(?:-\d+)?\s+"
    r"HP\s+(\d+)\s+ATK\s+(\d+)\s+DEF\s+(\d+)\s+"
    r"SPATK\s+(\d+)\s+SPDEF\s+(\d+)\s+SPEED\s+(\d+)\s*$"
)
_SECTION_HEADER_RE = re.compile(r"^--.+--\s*$")
_BASE_STATS_ROW_RE = re.compile(
    r"^\s*\d+\|([^|]+?)\s*\|[^|]*\|\s*(\d+)\|\s*(\d+)\|\s*(\d+)\|\s*(\d+)\|\s*(\d+)\|\s*(\d+)\|"
)
_MOVESET_HEADER_RE = re.compile(r"^\d{3}\s+(\S(?:.*\S)?)\s+->\s+.*$")
_MOVESET_LEVEL_RE = re.compile(r"^Level\s+(\d+)\s*:\s*(.+?)\s*$")


STAT_KEYS = ("hp", "atk", "def", "spa", "spd", "spe")


@dataclass
class MonEntry:
    name: str
    bst: int
    rate: int
    stats: dict[str, int] = field(default_factory=dict)


@dataclass
class AreaTable:
    name: str
    raw_rate: int
    mons: list[MonEntry]


@dataclass
class SeedData:
    seed_long: int
    starters: list[str] = field(default_factory=list)
    areas: dict[str, AreaTable] = field(default_factory=dict)
    bst_table: dict[str, int] = field(default_factory=dict)
    stats_table: dict[str, dict[str, int]] = field(default_factory=dict)
    movesets: dict[str, list[tuple[int, str]]] = field(default_factory=dict)

    @property
    def seed_id(self) -> str:
        return f"0x{self.seed_long:X}"


def parse(log_path: Path) -> SeedData:
    text = Path(log_path).read_text(encoding="utf-8-sig", errors="replace")
    return parse_text(text)


def parse_text(text: str) -> SeedData:
    stats_table = _parse_base_stats(text)
    bst_table = {n: sum(s.values()) for n, s in stats_table.items()}
    return SeedData(
        seed_long=_parse_seed(text),
        starters=_parse_starters(text),
        areas=_parse_wild_pokemon(text, bst_table, stats_table),
        bst_table=bst_table,
        stats_table=stats_table,
        movesets=_parse_movesets(text),
    )


def _parse_movesets(text: str) -> dict[str, list[tuple[int, str]]]:
    """Parse the --Pokemon Movesets-- section. Returns {name → [(level, move), ...]}.
    Section format per mon: header line `NNN <Name> -> <Evo>`, six stat lines,
    then `Level N : <Move>` lines until a blank line or `Egg Moves:` block."""
    section = _section(text, "Pokemon Movesets")
    if section is None:
        return {}
    out: dict[str, list[tuple[int, str]]] = {}
    current_name: str | None = None
    current_moves: list[tuple[int, str]] = []
    for line in section.splitlines():
        head = _MOVESET_HEADER_RE.match(line)
        if head:
            if current_name is not None:
                out[current_name] = current_moves
            current_name = head.group(1).strip()
            current_moves = []
            continue
        if current_name is None:
            continue
        lvl = _MOVESET_LEVEL_RE.match(line)
        if lvl:
            current_moves.append((int(lvl.group(1)), lvl.group(2).strip()))
    if current_name is not None:
        out[current_name] = current_moves
    return out


def _parse_base_stats(text: str) -> dict[str, dict[str, int]]:
    section = _section(text, "Pokemon Base Stats & Types")
    if section is None:
        return {}
    out: dict[str, dict[str, int]] = {}
    for line in section.splitlines():
        m = _BASE_STATS_ROW_RE.match(line)
        if m:
            name = m.group(1).strip()
            out[name] = {k: int(m.group(i)) for k, i in zip(STAT_KEYS, range(2, 8))}
    return out


def _parse_seed(text: str) -> int:
    m = _SEED_RE.search(text)
    if not m:
        raise ValueError("No 'Random Seed:' line found in log")
    return int(m.group(1))


def _parse_starters(text: str) -> list[str]:
    section = _section(text, "Random Starters")
    if section is None:
        return []
    return [m.group(1) for m in _STARTER_RE.finditer(section)]


def _parse_wild_pokemon(
    text: str,
    bst_table: dict[str, int],
    stats_table: dict[str, dict[str, int]],
) -> dict[str, AreaTable]:
    section = _section(text, "Wild Pokemon")
    if section is None:
        return {}
    areas: dict[str, AreaTable] = {}
    current: AreaTable | None = None
    rows: list[tuple[str, int]] = []
    for line in section.splitlines():
        header = _SET_HEADER_RE.match(line)
        if header:
            _flush(current, rows, areas, stats_table)
            current = AreaTable(name=header.group(2).strip(), raw_rate=int(header.group(3)), mons=[])
            rows = []
            continue
        row = _MON_ROW_RE.match(line)
        if row and current is not None:
            name = row.group(1)
            if name in bst_table:
                bst = bst_table[name]
            else:
                bst = sum(int(row.group(i)) for i in range(2, 8))
            rows.append((name, bst))
    _flush(current, rows, areas, stats_table)
    return areas


def _flush(
    area: AreaTable | None,
    rows: list[tuple[str, int]],
    out: dict[str, AreaTable],
    stats_table: dict[str, dict[str, int]],
) -> None:
    if area is None or not rows:
        return
    if area.name in out:
        return  # keep first occurrence (e.g. Floccesy Ranch early-game)
    rates = _slot_rates_for(rows)
    area.mons = [
        MonEntry(name=n, bst=b, rate=r, stats=stats_table.get(n, {}))
        for (n, b), r in zip(rows, rates)
    ]
    out[area.name] = area


def _slot_rates_for(rows: list[tuple[str, int]]) -> list[int]:
    if len(rows) == len(GRASS_SLOT_RATES):
        return list(GRASS_SLOT_RATES)
    even = 100 // len(rows)
    rates = [even] * len(rows)
    rates[0] += 100 - sum(rates)
    return rates


def _section(text: str, name: str) -> str | None:
    pattern = re.compile(rf"^--{re.escape(name)}--\s*$", re.MULTILINE)
    m = pattern.search(text)
    if not m:
        return None
    start = m.end()
    next_header = _SECTION_HEADER_RE.search(text, pos=start + 1, endpos=len(text))
    for nm in re.finditer(r"^--.+--\s*$", text[start:], re.MULTILINE):
        return text[start : start + nm.start()]
    return text[start:]
