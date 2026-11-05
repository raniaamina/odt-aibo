#!/usr/bin/env python3
"""Entrypoint for odt-aibo single binary / standalone executable.

Usage:
    ./odt-aibo [--host 127.0.0.1] [--port 8000] [--no-browser]
"""

import argparse
import sys
import threading
import time
import webbrowser
import uvicorn
from backend.main import app

__version__ = "0.1.0"


def _open_browser_delayed(url: str, delay: float = 1.0) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="odt-aibo - AI-powered ODT Translator")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5173, help="Port to bind (default: 5173)")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")
    parser.add_argument("-v", "--version", action="version", version=f"odt-aibo {__version__}")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    print("=" * 50)
    print(f"  odt-aibo v{__version__} is running!")
    print(f"  Access UI at: {url}")
    print("=" * 50)

    if not args.no_browser:
        threading.Thread(target=_open_browser_delayed, args=(url,), daemon=True).start()

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
