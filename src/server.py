"""Tiny HTTP server: serves the static UI + data, handles POST /api/generate
to produce a deterministic ROM for a chosen seed.

Replaces `python -m http.server` for the UI side."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from src import play
from src import state as state_mod

ROOT = Path(__file__).resolve().parent.parent
PLAY_CONFIG_PATH = state_mod.DATA_DIR / "play_config.json"
DEFAULT_OUTPUT_DIR = ROOT / "output"

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="rom-gen")
_in_flight: dict[int, threading.Lock] = {}
_in_flight_lock = threading.Lock()


def default_play_config() -> dict:
    return {
        "rom_path": str(play.DEFAULT_ROM) if play.DEFAULT_ROM.exists() else "",
        "output_dir": str(DEFAULT_OUTPUT_DIR),
    }


def load_play_config() -> dict:
    return state_mod.read_json(PLAY_CONFIG_PATH, default=default_play_config())


def save_play_config(payload: dict) -> dict:
    cfg = default_play_config()
    cfg.update({k: v for k, v in payload.items() if k in cfg})
    state_mod.write_atomic(PLAY_CONFIG_PATH, cfg)
    return cfg


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - stdlib name
        path = urlparse(self.path).path
        if path == "/api/play_config":
            return self._json(200, load_play_config())
        return super().do_GET()

    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path
        body = self._read_json()
        if path == "/api/play_config":
            return self._json(200, save_play_config(body))
        if path == "/api/generate":
            return self._handle_generate(body)
        if path == "/api/open_folder":
            return self._handle_open_folder(body)
        return self._json(404, {"error": f"unknown endpoint: {path}"})

    # ---- handlers ------------------------------------------------------------

    def _handle_generate(self, body: dict):
        try:
            seed = int(body["seed"])
        except (KeyError, ValueError, TypeError):
            return self._json(400, {"error": "missing or invalid 'seed'"})

        cfg = load_play_config()
        rom_path = body.get("rom_path") or cfg.get("rom_path") or str(play.DEFAULT_ROM)
        output_dir = body.get("output_dir") or cfg.get("output_dir") or str(DEFAULT_OUTPUT_DIR)

        # Coalesce concurrent requests for the same seed onto one job.
        with _in_flight_lock:
            lock = _in_flight.setdefault(seed, threading.Lock())

        if not lock.acquire(blocking=False):
            return self._json(429, {"error": f"seed {seed} already generating"})

        try:
            future = _executor.submit(play.generate_rom, seed, output_dir, rom_path)
            result = future.result()
        finally:
            lock.release()
            with _in_flight_lock:
                _in_flight.pop(seed, None)

        payload = {
            "success": result.success,
            "seed": result.seed,
            "output_path": result.output_path,
            "log_path": result.log_path,
            "elapsed_sec": round(result.elapsed_sec, 1),
            "error": result.error,
        }
        return self._json(200 if result.success else 500, payload)

    def _handle_open_folder(self, body: dict):
        path = body.get("path", "")
        target = Path(path).expanduser()
        if not target.exists():
            return self._json(404, {"error": f"not found: {target}"})
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except Exception as e:
            return self._json(500, {"error": str(e)})
        return self._json(200, {"opened": str(target)})

    # ---- helpers -------------------------------------------------------------

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def _json(self, status: int, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):  # disable caching of static files for live-reload UX
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format: str, *args):
        sys.stderr.write(f"[server] {self.address_string()} - {format % args}\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()

    os.chdir(ROOT)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"UI server: http://{args.host}:{args.port}")
    print(f"Serving from: {ROOT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        _executor.shutdown(wait=False, cancel_futures=True)
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
