"""Main loop: run UPR-ZX in parallel across N worker processes, parse,
score, log keepers. Runs until STOP file appears or Ctrl-C. Resumable via
scan_state.json."""
from __future__ import annotations

import argparse
import os
import signal
import sys
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime, timezone

from src import config as config_mod
from src import state as state_mod
from src.runner import RunnerConfig
from src.worker import init_worker, run_one_seed

STATE_EVERY = 10


class GracefulStop:
    def __init__(self) -> None:
        self.stop = False
        signal.signal(signal.SIGINT, self._handle)
        signal.signal(signal.SIGTERM, self._handle)

    def _handle(self, *_):
        if not self.stop:
            print("\nStop signal received, draining in-flight seeds...", flush=True)
        self.stop = True


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _default_workers() -> int:
    cores = os.cpu_count() or 1
    return max(1, cores - 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=_default_workers(), help="Parallel UPR-ZX processes (default: cpu_count - 1)")
    ap.add_argument("--worker-id", default="main", help="Tag for output files. Default 'main' writes to keepers.json.")
    ap.add_argument("--max-seeds", type=int, default=None, help="Stop after N seeds (default: forever)")
    args = ap.parse_args()

    cfg = config_mod.load()
    try:
        RunnerConfig().validate()
    except FileNotFoundError as e:
        print(f"Setup error: {e}", file=sys.stderr)
        return 1

    keepers_file = state_mod.keepers_path(args.worker_id)
    state_file = state_mod.state_path(args.worker_id)
    progress_file = state_mod.progress_path(args.worker_id)

    state = state_mod.read_json(
        state_file,
        default={"scanned": 0, "keepers": 0, "started_at": _now_iso(), "last_seed_id": None},
    )
    state["resumed_at"] = _now_iso()

    print(f"Worker {args.worker_id} starting with {args.workers} parallel processes.")
    print(f"Already scanned: {state['scanned']}, keepers: {state['keepers']}.")
    print(f"Pivots: {cfg.pivots}")
    print(f"Carry: {sorted(cfg.carry)}")
    print(f"Output: {keepers_file}")

    stopper = GracefulStop()
    started = time.time()
    sessions_scanned = 0

    with ProcessPoolExecutor(max_workers=args.workers, initializer=init_worker) as pool:
        in_flight = set()
        try:
            while not stopper.stop and not state_mod.stop_requested():
                if args.max_seeds is not None and state["scanned"] >= args.max_seeds:
                    print(f"Reached --max-seeds={args.max_seeds}, draining and exiting.")
                    break
                while len(in_flight) < args.workers:
                    in_flight.add(pool.submit(run_one_seed))
                done, in_flight = wait(in_flight, return_when=FIRST_COMPLETED)
                for fut in done:
                    _handle_result(fut, state, keepers_file)
                    sessions_scanned += 1
                _emit_progress(state, progress_file, started, sessions_scanned, args)
                if state["scanned"] % STATE_EVERY == 0:
                    state_mod.write_atomic(state_file, state)

            for fut in in_flight:
                _handle_result(fut, state, keepers_file)
                sessions_scanned += 1
        finally:
            state_mod.write_atomic(state_file, state)
            _emit_progress(state, progress_file, started, sessions_scanned, args, final=True)

    print(f"\nFinal: scanned={state['scanned']} keepers={state['keepers']}")
    return 0


def _handle_result(fut, state: dict, keepers_file) -> None:
    try:
        seed_id, result = fut.result()
    except Exception as e:
        # Randomizer occasionally throws on a bad seed; log + skip but still
        # count it as scanned so the throughput math stays honest.
        state["scanned"] += 1
        state.setdefault("errors", 0)
        state["errors"] += 1
        print(f"  scan error (#{state['errors']}): {type(e).__name__}: {str(e)[:2000]}", file=sys.stderr, flush=True)
        return
    state["scanned"] += 1
    state["last_seed_id"] = seed_id
    if result is not None:
        state["keepers"] += 1
        state_mod.append_keeper(keepers_file, result)
        print(
            f"  KEEP {seed_id}  score={result['score']}  floor={result['floor']}"
            f"  carry={result['carry']}  starter={result['starter']}",
            flush=True,
        )


def _emit_progress(state: dict, path, started: float, session_count: int, args, final: bool = False) -> None:
    elapsed = max(time.time() - started, 1e-6)
    sps = session_count / elapsed
    state_mod.write_atomic(path, {
        "worker_id": args.worker_id,
        "workers": args.workers,
        "scanned": state["scanned"],
        "keepers": state["keepers"],
        "session_scanned": session_count,
        "seeds_per_min": round(sps * 60, 1),
        "last_seed_id": state["last_seed_id"],
        "updated_at": _now_iso(),
        "stop_pending": state_mod.stop_requested() or final,
    })


if __name__ == "__main__":
    sys.exit(main())
