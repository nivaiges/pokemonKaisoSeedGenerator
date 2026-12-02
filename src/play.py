"""Drive randomizer/SeedRandomizer.class to produce a deterministic
ROM for a given seed. Used by the Generate-ROM button in the UI."""
from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JAR = ROOT / "randomizer" / "PokeRandoZX.jar"
HELPER_CLASS = ROOT / "randomizer" / "SeedRandomizer.class"
DEFAULT_SETTINGS = ROOT / "randomizer" / "settings.rnqs"
DEFAULT_ROM = ROOT / "randomizer" / "pokemon-bw2.nds"
DEFAULT_OUTPUT_DIR = ROOT / "output"

# JVM heap matches the launcher's recommended setting.
JAVA_HEAP = "-Xmx4608M"
DEFAULT_TIMEOUT_SEC = 180


@dataclass
class PlayResult:
    success: bool
    seed: int
    output_path: str | None
    log_path: str | None
    elapsed_sec: float
    error: str | None = None


def filename_for_seed(seed: int) -> str:
    return f"KaisoSeed_{seed}.nds"


def generate_rom(
    seed: int,
    output_dir: str | os.PathLike,
    rom_path: str | os.PathLike | None = None,
    settings_path: str | os.PathLike | None = None,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
) -> PlayResult:
    """Spawn SeedRandomizer to produce <output_dir>/KaisoSeed_<seed>.nds."""
    rom = Path(rom_path) if rom_path else DEFAULT_ROM
    settings = Path(settings_path) if settings_path else DEFAULT_SETTINGS
    out_dir = Path(output_dir).expanduser().resolve()

    for label, p in [("PokeRandoZX.jar", JAR), ("SeedRandomizer.class", HELPER_CLASS), ("settings.rnqs", settings)]:
        if not p.exists():
            return PlayResult(False, seed, None, None, 0.0, f"missing required file: {label} at {p}")
    if not rom.exists():
        return PlayResult(False, seed, None, None, 0.0, f"clean ROM not found: {rom}")

    out_dir.mkdir(parents=True, exist_ok=True)
    output_rom = out_dir / filename_for_seed(seed)
    log_path = output_rom.with_suffix(".nds.log")

    classpath = str(JAR) + os.pathsep + str(JAR.parent)

    t0 = time.time()
    try:
        result = subprocess.run(
            ["java", JAVA_HEAP, "-cp", classpath, "SeedRandomizer",
             str(seed), str(rom), str(output_rom), str(settings), str(log_path)],
            capture_output=True, text=True, timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired:
        return PlayResult(False, seed, None, None, time.time() - t0, f"timed out after {timeout_sec}s")

    elapsed = time.time() - t0
    if result.returncode != 0 or not output_rom.exists():
        err = (result.stderr or result.stdout or "").strip()
        return PlayResult(False, seed, None, None, elapsed, err[-2000:] or f"exit {result.returncode}")

    return PlayResult(True, seed, str(output_rom), str(log_path) if log_path.exists() else None, elapsed)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int)
    ap.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    ap.add_argument("--rom", default=None)
    ap.add_argument("--settings", default=None)
    args = ap.parse_args()

    res = generate_rom(args.seed, args.output_dir, args.rom, args.settings)
    if res.success:
        print(f"OK ({res.elapsed_sec:.1f}s): {res.output_path}")
    else:
        print(f"FAIL ({res.elapsed_sec:.1f}s): {res.error}")
        raise SystemExit(1)
