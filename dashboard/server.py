"""A small local web server for the dashboard. Standard library only.

It listens on 127.0.0.1 only, so only this computer can open it. A request is
refused if it comes from another website (Origin) or another host name (Host),
so a page open in another browser tab cannot press Approve for you.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .desk import Desk

HOST, PORT = "127.0.0.1", 8765
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
PAGE = Path(__file__).with_name("index.html")
MAX_BODY = 10_000

desk = Desk()


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type="application/json", extra_headers=()):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        for name, value in extra_headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
            "connect-src 'self'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, payload):
        self._send(status, json.dumps(payload))

    def _same_origin(self):
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin.replace("localhost", "127.0.0.1") == f"http://127.0.0.1:{PORT}"

    def do_GET(self):
        if not self._same_origin():
            return self._json(403, {"error": "Not allowed."})
        if self.path == "/":
            return self._send(200, PAGE.read_bytes(), "text/html")
        if self.path == "/api/state":
            return self._json(200, desk.state())
        if self.path == "/api/history.csv":
            return self._send(
                200, desk.csv_text(), "text/csv",
                [("Content-Disposition", 'attachment; filename="decision-history.csv"')],
            )
        self._json(404, {"error": "Not found."})

    def do_POST(self):
        if not self._same_origin() or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._json(403, {"error": "Not allowed."})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= MAX_BODY:
                raise ValueError("body size")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except ValueError:
            return self._json(400, {"error": "That request could not be read."})

        error = None
        if self.path == "/api/run":
            if not desk.start(str(body.get("scenario", ""))):
                error = "Unknown scenario."
        elif self.path == "/api/decide":
            try:
                approval_id = int(body.get("id"))
            except (TypeError, ValueError):
                return self._json(400, {"error": "Missing request id."})
            error = desk.decide(approval_id, str(body.get("reviewer", "")), str(body.get("decision", "")))
        elif self.path == "/api/cancel":
            desk.cancel_pending()
        elif self.path == "/api/clear":
            error = desk.clear_history()
        else:
            return self._json(404, {"error": "Not found."})
        self._json(409 if error else 200, {"error": error} if error else {"ok": True})


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"AI Risk & Compliance Dashboard (simulated): http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
