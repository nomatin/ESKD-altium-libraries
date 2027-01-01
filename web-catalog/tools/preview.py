#!/usr/bin/env python3
"""Open a built catalog or Pages emulation locally; no public hosting."""
from __future__ import annotations
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import webbrowser

PAGES = "ESKD-altium-libraries"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path(__file__).resolve().parent
    parser.add_argument("--root", type=Path, default=default, help="Directory containing Pages subdirectory and catalog-assets, or a full dist.")
    parser.add_argument("--port", type=int, default=0, help="0 chooses a free local port.")
    parser.add_argument("--no-open", action="store_true", help="Do not launch a browser.")
    args = parser.parse_args()
    root = args.root.resolve()
    if (root / PAGES / "index.html").is_file():
        route = f"/{PAGES}/#/all"
    elif (root / "index.html").is_file():
        route = "/#/all"
    else:
        parser.error("Choose extracted preview emulation root or full built dist.")
    class Handler(SimpleHTTPRequestHandler):
        # Do not depend on Windows registry MIME associations: ES modules fail
        # under nosniff if .js is sent as text/plain. The worker itself decodes
        # our .gz files, so they must not receive Content-Encoding: gzip.
        extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
            ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
            ".json": "application/json", ".svg": "image/svg+xml", ".webp": "image/webp",
            ".wasm": "application/wasm", ".gz": "application/octet-stream",
            ".html": "text/html", ".png": "image/png"}
        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            super().end_headers()
    server = ThreadingHTTPServer(("127.0.0.1", args.port),
                                functools.partial(Handler, directory=str(root)))
    url = f"http://127.0.0.1:{server.server_port}{route}"
    print(f"ESKD component catalog: {url}\nLocal access only. Ctrl+C to stop.", flush=True)
    if not args.no_open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__ == "__main__":
    main()
