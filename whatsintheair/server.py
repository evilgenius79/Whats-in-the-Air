"""The local web page and its live feed.

Standard library only, so there is nothing to install besides Python itself.
The page is served on this computer; the browser stays connected to
``/api/events`` (Server-Sent Events) and is pushed each feed line, device
update and status change as it happens.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, bands as bandplan, describe
from .tracker import Tracker

WEB_DIR = Path(__file__).resolve().parent / "web"
KEEPALIVE_S = 15


class Hub:
    """Shared state plus fan-out to every connected browser."""

    def __init__(self, tracker: Tracker, plan: list[bandplan.Band], region: str, demo: bool):
        self.tracker = tracker
        self.plan = plan
        self.region = region
        self.demo = demo
        self.started = time.time()
        self.status = {"state": "starting", "message": "Starting up.", "band": None}
        self._clients: set[queue.Queue] = set()
        self._lock = threading.Lock()

    # -- called by the receiver thread -----------------------------------
    def on_message(self, msg: dict) -> None:
        try:
            device, event = self.tracker.ingest(msg)
        except ValueError:
            return
        self.publish("device", device)
        if event:
            self.publish("feed", event)

    def on_status(self, status: dict) -> None:
        self.status = status
        self.publish("status", status)

    # -- browser side ----------------------------------------------------
    def publish(self, kind: str, data: dict) -> None:
        with self._lock:
            clients = list(self._clients)
        for q in clients:
            try:
                q.put_nowait((kind, data))
            except queue.Full:
                pass  # a stalled browser tab; it resyncs from /api/state

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=500)
        with self._lock:
            self._clients.add(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            self._clients.discard(q)

    def state(self) -> dict:
        snap = self.tracker.snapshot()
        snap.update({
            "version": __version__,
            "demo": self.demo,
            "region": self.region,
            "started": self.started,
            "now": time.time(),
            "status": self.status,
            "bands": [b.as_dict() for b in self.plan],
            "kinds": {k: {"noun": v[0], "plural": v[1]} for k, v in describe.KINDS.items()},
        })
        return snap


def make_handler(hub: Hub):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"WhatsInTheAir/{__version__}"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args) -> None:  # keep the console quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/state":
                self._send(200, json.dumps(hub.state()).encode(), "application/json")
            elif path == "/api/events":
                self._events()
            else:
                self._send(404, b"Not found", "text/plain")

        def _events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            q = hub.subscribe()
            try:
                while True:
                    try:
                        kind, data = q.get(timeout=KEEPALIVE_S)
                        chunk = f"event: {kind}\ndata: {json.dumps(data)}\n\n"
                    except queue.Empty:
                        chunk = ": still here\n\n"
                    self.wfile.write(chunk.encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionError, OSError):
                pass
            finally:
                hub.unsubscribe(q)

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(hub: Hub, host: str, port: int) -> Server:
    return Server((host, port), make_handler(hub))
