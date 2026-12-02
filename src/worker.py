"""Per-task worker for ProcessPoolExecutor. Holds runner+config state
that's expensive to build, reuses it across many seeds.

UPR-ZX writes its tmp_<rom_name>/ scratch directory next to the JAR file,
so parallel workers must each have their own copy of the JAR. We hard-link
both JAR and ROM into a per-worker dir to keep this cheap on NTFS.
"""
from __future__ import annotations

import dataclasses
import os
import shutil
from pathlib import Path

from src.config import load
from src.parser import parse
from src.runner import RunnerConfig, run_one
from src.scorer import score_seed

_CFG = None
_RUNNER = None


def init_worker() -> None:
    """Called once when each worker process starts."""
    global _CFG, _RUNNER
    _CFG = load()
    base = RunnerConfig()
    base.validate()
    _RUNNER = _isolate_for_worker(base)


def _isolate_for_worker(base: RunnerConfig) -> RunnerConfig:
    worker_dir = base.tmp_dir / f"worker-{os.getpid()}"
    worker_dir.mkdir(parents=True, exist_ok=True)
    jar_link = _link_or_copy(base.jar, worker_dir / base.jar.name)
    rom_link = _link_or_copy(base.rom, worker_dir / base.rom.name)
    return dataclasses.replace(base, jar=jar_link, rom=rom_link, tmp_dir=worker_dir)


def _link_or_copy(src: Path, dst: Path) -> Path:
    if dst.exists():
        return dst
    try:
        os.link(src, dst)  # hard link: free on NTFS, same volume only
    except OSError:
        shutil.copy2(src, dst)  # fallback if cross-device or unsupported
    return dst


def run_one_seed(_unused=None) -> tuple[str, dict | None]:
    """Run one seed end-to-end. Returns (seed_id, scored_result_or_None)."""
    with run_one(_RUNNER) as log_path:
        seed = parse(log_path)
        result = score_seed(seed, _CFG)
        return (seed.seed_id, result)
