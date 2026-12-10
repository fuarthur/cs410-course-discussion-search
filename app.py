"""Serve the CS50 discussion search interface on the local computer."""

import argparse
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from search import METHODS, SearchIndex


ROOT = Path(__file__).resolve().parent
STATIC = {
    "/api/benchmark": ("benchmark.json", "application/json; charset=utf-8"),
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
MAX_QUERY_LENGTH = 400


class SearchHandler(BaseHTTPRequestHandler):
    def send_body(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, data, status=200):
        self.send_body(json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                       "application/json; charset=utf-8", status)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in STATIC:
            filename, mime = STATIC[url.path]
            self.send_body((ROOT / "web" / filename).read_bytes(), mime)
        elif url.path == "/api/collection":
            self.send_json({"threads": self.server.thread_count,
                            "answers": self.server.index.answer_count})
        elif url.path == "/api/search":
            self.run_search(parse_qs(url.query, keep_blank_values=True))
        else:
            self.send_json({"error": "Page not found."}, 404)

    def run_search(self, params):
        query = params.get("q", [""])[0].strip()
        method = params.get("method", ["hybrid"])[0]
        if not 1 <= len(query) <= MAX_QUERY_LENGTH:
            self.send_json({"error": "Enter a search of 1 to 400 characters."}, 400)
            return
        if method not in METHODS:
            self.send_json({"error": "Choose a listed retrieval method."}, 400)
            return
        try:
            limit = int(params.get("limit", ["5"])[0])
            if not 1 <= limit <= 20:
                raise ValueError
        except ValueError:
            self.send_json({"error": "The result limit must be an integer from 1 to 20."}, 400)
            return

        with self.server.query_lock:
            start = perf_counter()
            ranked = self.server.index.search_hits(query, method, limit)
            elapsed = (perf_counter() - start) * 1000
            results = [hit for hit in ranked if math.isfinite(hit["score"])]
        self.send_json({"query": query, "method": method, "elapsed_ms": round(elapsed, 2),
                        "results": results})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="Local port (default 8765)")
    args = parser.parse_args()
    if not 0 < args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    threads = json.loads((ROOT / "data" / "threads.json").read_text(encoding="utf-8"))
    try:
        index = SearchIndex(threads)
    except ImportError as error:
        parser.exit(1, f"{error}\n")
    with ThreadingHTTPServer(("127.0.0.1", args.port), SearchHandler) as server:
        server.index = index
        server.query_lock = Lock()
        server.thread_count = len(threads)
        print(f"Open http://127.0.0.1:{args.port}  ({len(threads)} threads). Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
