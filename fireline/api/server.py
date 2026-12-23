"""``make run``: a local-only web server using the standard library."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

from . import data

PAGE = Path(__file__).resolve().parents[1] / "ui" / "index.html"


def route(path: str, q: dict[str, str]) -> dict:
    """Dispatch one API request. Bad input raises KeyError or ValueError."""
    if path == "/api/summary":
        return data.summary()
    if path == "/api/blind":
        if q["sector"] not in ("BLIND01", "BLIND02") or not 0 <= int(q["step"]) <= 72:
            raise ValueError("unknown sector or step")
        return data.blind(q["sector"], int(q["step"]))
    case, seed = q["case"], int(q["seed"])
    if path == "/api/replay":
        return data.replay(case, seed)
    if path == "/api/brief":
        return data.brief(case, seed)
    if path == "/api/forecast" and 0 <= int(q["step"]) <= 36:
        return data.forecast(case, seed, q["strategy"], int(q["step"]))
    raise ValueError("unknown request")


class Handler(BaseHTTPRequestHandler):
    """Serves the page and the JSON API."""

    def do_GET(self) -> None:
        url = urlparse(self.path)
        status, kind = 200, "application/json"
        if url.path in ("/", "", "/index.html"):
            body, kind = PAGE.read_bytes(), "text/html; charset=utf-8"
        elif url.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        else:
            try:
                body = json.dumps(route(url.path, dict(parse_qsl(url.query)))).encode()
            except (KeyError, ValueError) as error:
                status, body = 400, json.dumps({"error": str(error)}).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    """Serve on localhost."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    page_url = f"http://127.0.0.1:{args.port}/?seed={args.seed}"
    print(f"Open {page_url}")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
