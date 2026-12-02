"""Atomic JSON readers + writers for keepers, state, and progress files."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
STOP_FILE = ROOT / "STOP"


def write_atomic(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        _replace_with_retry(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _replace_with_retry(src: str, dst: Path, attempts: int = 8, base_delay: float = 0.02) -> None:
    """os.replace can race with antivirus/IDE indexers on Windows. Retry briefly."""
    last_err: Exception | None = None
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError as e:
            last_err = e
            time.sleep(base_delay * (2 ** i))
    raise last_err if last_err else OSError(f"failed to replace {dst}")


def read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def stop_requested() -> bool:
    return STOP_FILE.exists()


def keepers_path(worker_id: str | int = "main") -> Path:
    return DATA_DIR / (f"keepers-{worker_id}.json" if worker_id != "main" else "keepers.json")


def state_path(worker_id: str | int = "main") -> Path:
    return DATA_DIR / (f"scan_state-{worker_id}.json" if worker_id != "main" else "scan_state.json")


def progress_path(worker_id: str | int = "main") -> Path:
    return DATA_DIR / (f"progress-{worker_id}.json" if worker_id != "main" else "progress.json")


def append_keeper(path: Path, keeper: dict) -> None:
    existing = read_json(path, default=[])
    existing.append(keeper)
    write_atomic(path, existing)
