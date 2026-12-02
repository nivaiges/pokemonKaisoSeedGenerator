# pokemonKaisoSeedGenerator

Overnight scanner for Pokemon BW2 Kaizo randomizer seeds. Scores each seed against a configurable rubric (carry-list mons, BST thresholds, per-area floors), logs the keepers, and serves them in a sortable browser UI. Click any keeper → one click to generate a ready-to-play randomized ROM.

See [PLAN.md](PLAN.md) for architecture.

## One-time setup

You need three things on your machine:

1. **Java** — JRE 8 or newer. Download from https://adoptium.net/ if you don't have it. Test in a terminal: `java -version` should print something.
2. **Python** — 3.11 or newer. https://www.python.org/downloads/. Test: `python --version`.
3. **Your own Pokemon Black 2 (or White 2) ROM** — `.nds` file, not distributed with this repo.

Then:

1. Clone or download this repo.
2. Drop your ROM into `randomizer/pokemon-bw2.nds` (the path is configurable in the UI later — this is just the default).
3. Run `pip install -e .` (sets up the Python package).
4. Double-click `run.bat`. Done.

## Configuration

- [config/carry.json](config/carry.json) — your hand-picked "auto-keep" mons
- [config/thresholds.json](config/thresholds.json) — score cutoffs
- [config/pivots.json](config/pivots.json) — pivot area display names

## Run

**Easy mode:** double-click [run.bat](run.bat). It asks for worker count + max-seeds, then starts both the scanner and the web UI. Open http://localhost:8000 to watch keepers come in.

To stop: double-click [stop.bat](stop.bat) (graceful — finishes in-flight seeds), or Ctrl-C in the scanner window.

**Manual mode:**
```bash
PYTHONPATH=. python -m src.scan                  # default: cpu_count - 1 workers
PYTHONPATH=. python -m src.scan --workers 4      # tune to your machine
PYTHONPATH=. python -m src.scan --max-seeds 100  # bounded run
touch STOP                                       # graceful shutdown signal
```

**Tuning `--workers`:** more workers ≠ more throughput past a point — each worker writes a ~256MB scratch ROM and disk I/O saturates. Empirically on a 20-core / NVMe machine: 1 worker = ~7s/seed, 4 workers = ~2.6s/seed (2.7x), 8 workers = ~1.7s/seed (4.2x). Try 4–8 first. A RAM disk for `tmp/` would lift the ceiling.

## Browse keepers

`run.bat` starts the UI server automatically (it's the bundled [src/server.py](src/server.py), not stock `http.server`). If you ran the scanner manually, start the UI yourself:

```bash
PYTHONPATH=. python -m src.server
```

Then open http://localhost:8000/. Auto-polls `data/keepers.json` and `data/progress.json` every 5s. Press the **Pause** button to stop polling without killing the scan.

## Play a kept seed

Once the scanner finds keepers you like:

1. Open the UI, expand the **Play settings** panel at the top, fill in:
   - **Clean ROM path** — where your unpatched BW2 ROM lives.
   - **Output directory** — where generated ROMs should go.

   Click **Save**. (Stored in `data/play_config.json`, gitignored.)

2. In any keeper row, click **Generate ROM**. ~12s later, `<output_dir>/KaisoSeed_<decimal_seed>.nds` is ready.

3. Open that file in BizHawk (or any DS emulator) and start your run.

The seed bubble in each row is also click-to-copy if you'd rather paste the decimal into UPR-ZX's GUI manually.

### How it works (and how to rebuild the helper)

The CLI mode of UPR-ZX doesn't accept a seed flag, so [randomizer/SeedRandomizer.java](randomizer/SeedRandomizer.java) wraps it: it loads the same `settings.rnqs` the scanner uses, sets the seed explicitly, and calls UPR-ZX's 3-arg `randomize(filename, log, seed)` directly. The compiled `.class` is committed.

Friends only need the JRE. To rebuild from source you need a JDK:

```bash
cd randomizer
javac -cp PokeRandoZX.jar SeedRandomizer.java
```
