"""Spawn UPR-ZX as a subprocess, return the log path."""
from __future__ import annotations

import os
import subprocess
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JAR = ROOT / "randomizer" / "PokeRandoZX.jar"
DEFAULT_ROM = ROOT / "randomizer" / "pokemon-bw2.nds"
DEFAULT_SETTINGS = ROOT / "randomizer" / "settings.rnqs"
DEFAULT_TMP = ROOT / "tmp"


@dataclass(frozen=True)
class RunnerConfig:
    jar: Path = DEFAULT_JAR
    rom: Path = DEFAULT_ROM
    settings: Path = DEFAULT_SETTINGS
    tmp_dir: Path = DEFAULT_TMP
    java_bin: str = "java"
    timeout_sec: int = 120

    def validate(self) -> None:
        for label, path in [("jar", self.jar), ("rom", self.rom), ("settings", self.settings)]:
            if not path.exists():
                raise FileNotFoundError(f"Missing {label}: {path}")


@contextmanager
def run_one(cfg: RunnerConfig):
    """Run UPR-ZX once. Yields the path to the log file. Cleans up on exit."""
    cfg.tmp_dir.mkdir(parents=True, exist_ok=True)
    out_rom = cfg.tmp_dir / f"seed-{uuid.uuid4().hex}.nds"
    log_path = out_rom.with_suffix(".nds.log")
    try:
        result = subprocess.run(
            [
                cfg.java_bin, "-Xmx4608M", "-jar", str(cfg.jar), "cli",
                "-i", str(cfg.rom),
                "-o", str(out_rom),
                "-s", str(cfg.settings),
                "-l",
            ],
            cwd=str(cfg.tmp_dir),
            capture_output=True,
            text=True,
            timeout=cfg.timeout_sec,
        )
        if result.returncode != 0 or not log_path.exists():
            raise RunnerError(
                f"UPR-ZX failed (exit={result.returncode}). "
                f"stderr: {result.stderr[:2000]}"
            )
        yield log_path
    finally:
        for p in (out_rom, log_path):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass


class RunnerError(RuntimeError):
    pass
