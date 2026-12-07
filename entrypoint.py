#!/usr/bin/env python3
"""Entrypoint for odt-aibo single binary / standalone executable.

Usage:
    ./odt-aibo [--host 127.0.0.1] [--port 5173] [--no-browser] [--strict-port]
"""

import argparse
import os
import socket
import threading
import time
import webbrowser
import uvicorn
from backend.main import app

__version__ = "0.1.0"


def _is_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _pick_port(host: str, preferred: int) -> int:
    if _is_free(host, preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def _open_browser_delayed(url: str, delay: float = 1.0) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="odt-aibo - AI-powered ODT Translator")
    parser.add_argument(
        "--host",
        default=os.environ.get("ODT_AIBO_HOST", "127.0.0.1"),
        help="Host to bind (default: 127.0.0.1; use 0.0.0.0 for LAN)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("ODT_AIBO_PORT", "0")) or None,
        help="Port to bind (default: 5173, falls back to a random free port)",
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")
    parser.add_argument("--strict-port", action="store_true", help="Fail if --port is busy instead of falling back")
    parser.add_argument("-v", "--version", action="version", version=f"odt-aibo {__version__}")
    args = parser.parse_args()

    if args.port:
        if args.strict_port and not _is_free(args.host, args.port):
            raise SystemExit(f"Port {args.port} is busy on {args.host}")
        port = args.port if _is_free(args.host, args.port) else _pick_port(args.host, args.port)
    else:
        port = _pick_port(args.host, 5173)

    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    url = f"http://{display_host}:{port}"
    print("=" * 50)
    print(f"  odt-aibo v{__version__} is running!")
    print(f"  Access UI at: {url}")
    print("=" * 50)

    if not args.no_browser:
        threading.Thread(target=_open_browser_delayed, args=(url,), daemon=True).start()

    uvicorn.run(app, host=args.host, port=port, log_level="info")


if __name__ == "__main__":
    main()
