# Kaizo Seed Generator — Architecture Plan

## Goal

Run overnight: churn through Pokemon BW2 Kaizo randomizer seeds, score each one against a hand-tuned rubric (carry-list mons, BST thresholds, per-area floors), log the keepers, and browse them in a sortable web UI to pick which seed to actually play.

Domain shorthand:
- **Ironman** — first encounter on each route is locked, can't reroll.
- **Pivots** — 3 critical encounter areas: Route 19, Route 20, Floccesy Ranch.
- **Carry list** — small hand-picked list (~10 mons) of "this alone wins the run" tier.

## Locked decisions

| Decision | Resolution |
|---|---|
| Encounter extraction | Drive UPR-ZX CLI as subprocess, parse the `.log` file |
| Starter rule | Parse all 3 from log; **best-of-3** scoring (highest scorer wins) |
| BST source | **Sum inline stats per row** in the log (no separate table) |
| Encounter rates | Apply BW2 grass slot-rate template by index (no per-mon rates in log) |
| UPR-ZX setup | **Vendor pinned JAR + starter `.rnqs`** in `randomizer/` |
| Architecture | **One scan.py process with `ProcessPoolExecutor` (N workers)**, no emulator integration. Each worker hard-links the JAR + ROM into its own `tmp/worker-<pid>/` dir to isolate UPR-ZX's `tmp_<game>/` scratch (which lives next to the JAR). |
| Output format | `data/keepers.json` — atomic writes, consumed by UI |
| Resumability | `data/scan_state.json` updated every N seeds |
| Kill switch | `STOP` file in cwd + Ctrl-C |

## Real log format (resolved by inspecting fixture)

- **Random seed** at line 2: `Random Seed: <long>`.
- **Starters** in `--Random Starters--` section: `Set starter N to <Name>`. All 3 logged.
- **Wild Pokemon** in `--Wild Pokemon--` section. Each table:
  - Header: `Set #N - <Area Name> (rate=N)` — area name format is e.g. `Route 19 Grass/Cave`, `Route 20 Doubles Grass`, `Floccesy Ranch Surfing`. The slot type is part of the name.
  - Rows: `<Name> Lv<N>` or `<Name> Lvs <N>-<N>` followed by `HP <n> ATK <n> DEF <n> SPATK <n> SPDEF <n> SPEED <n>`.
  - 12 slots per Grass/Cave table = standard BW2 grass format.
- **No per-mon rate is logged** → apply BW2 grass slot-rate template by index: `[20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]`.
- **BST = sum of inline stats per row.** Stats are randomized in this `.rnqs` but totals are preserved (verified: Garchomp shows total ≈ 600).
- **Floccesy Ranch appears twice** (early + late game). Match first occurrence.
- **Pivot area config now uses full sub-area names** (e.g. `Route 19 Grass/Cave`, not `Route 19`). Lets the user pick exactly which slot type to score.

## Project structure

```
pokemon/
├── index.html                  # existing UI
├── PLAN.md                     # this file
├── README.md                   # setup + run instructions
├── pyproject.toml
├── .gitignore                  # ROMs, *.log, tmp/, data/keepers*.json
├── data/
│   ├── keepers.json            # output, consumed by UI
│   ├── scan_state.json         # resumable counters
│   └── progress.json           # live UI counters
├── config/
│   ├── carry.json              # ~10 hand-picked mons
│   ├── thresholds.json         # min_total_score, min_floor, bst_threshold
│   └── pivots.json             # pivot area display names
├── randomizer/
│   ├── PokeRandoZX.jar         # vendored UPR-ZX (pinned)
│   ├── settings.rnqs           # starter Kaizo settings
│   └── pokemon-bw2.nds         # base ROM (gitignored)
├── src/
│   ├── scan.py                 # main loop entry point
│   ├── runner.py               # UPR-ZX subprocess wrapper
│   ├── parser.py               # log → SeedData
│   ├── scorer.py               # pure scoring functions
│   ├── config.py               # JSON loaders + validation
│   ├── state.py                # resume + kill switch
│   └── output.py               # atomic JSON writer
├── tests/
│   ├── fixtures/
│   │   └── log_sample_*.txt    # captured real logs
│   ├── test_parser.py
│   └── test_scorer.py
└── tmp/                        # per-worker scratch (gitignored)
```

## Data flow

```
scan.py loop (per iteration, per worker):
   1. runner.run_one() → java -jar UPR-ZX -i rom -o tmp/out.nds -s settings -l
                       → returns log_path
   2. parser.parse(log_path) → SeedData {
          seed_id, starters: [Mon, Mon, Mon],
          areas: { name → [MonEntry(name, bst, rate)] },
          bst_table: { name → bst }   # extracted from log
      }
   3. scorer.score(seed_data, config) → SeedResult | None
   4. if SeedResult: output.append(keepers.json) atomically
      state.bump()
   5. cleanup tmp/
```

UI: replace hardcoded `seeds` array in [index.html](index.html#L387) with `fetch('data/keepers.json')`, auto-poll every 5s.

## Scoring (pure, unit-testable)

```python
def score_seed(seed_data, config) -> SeedResult | None:
    starter = best_of(seed_data.starters, config)   # highest-scoring of 3
    if starter.name in config.carry:
        return build_result(...)                    # auto-keep

    areas = [score_area(a, config) for a in seed_data.pivot_areas]
    if any(a.carry_hits > 0 for a in areas):
        return build_result(...)

    total = sum(a.score for a in areas)
    floor = min(a.score for a in areas)
    if total >= config.min_total_score and floor >= config.min_floor:
        return build_result(...)

    return None
```

`area_score = sum(bst * rate / 100 for mon in table)` — weighted expected BST.

## Config files

`config/carry.json`
```json
{ "mons": ["Garchomp", "Salamence", "Tyranitar", "Hydreigon", "Excadrill"] }
```

`config/thresholds.json`
```json
{ "min_total_score": 1200, "min_floor": 250, "bst_threshold": 480 }
```

`config/pivots.json`
```json
{ "areas": ["Route 19", "Route 20", "Floccesy Ranch"] }
```

## Overnight execution

- `python -m src.scan` runs forever; spawn N copies for parallelism (each writes `data/keepers-<pid>.json`, merged later or merged in-browser).
- Per-iteration: check for `STOP` file → exit cleanly.
- State written atomically every 10 seeds.
- All exceptions caught + logged; one bad seed never kills the run.
- `data/progress.json` updated each iteration for UI live header.

## Testing

1. **Parser**: snapshot tests against captured real `.log` fixtures.
2. **Scorer**: pure-function unit tests with handcrafted dicts. Cover carry-starter, carry-pivot, high-total-good-floor, high-total-dead-floor, just-below-thresholds, edge cases.
3. **End-to-end smoke** (optional): one real seed → assert output JSON validates against schema.

## Implementation order

1. Project skeleton (this commit).
2. **User runs UPR-ZX manually once with `-l`** → produces a fixture log.
3. Parser written against the real fixture.
4. Scorer + unit tests.
5. Runner (subprocess wrapper) + scan main loop.
6. UI rewire (replace hardcoded array, add auto-poll).
7. Parallelism (N workers + merge step).
