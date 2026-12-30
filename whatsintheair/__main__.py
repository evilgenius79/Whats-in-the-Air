"""Command line entry point: ``python -m whatsintheair`` or the packaged exe."""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
import webbrowser

from . import __version__, bands as bandplan
from .receiver import DemoReceiver, Receiver, find_rtl433, supports_log_output
from .server import Hub, serve
from .tracker import Tracker

DEFAULT_PORT = 8765


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="whatsintheair",
        description="Plug in an RTL-SDR dongle and see, in plain English, "
                    "what is transmitting around you.",
    )
    p.add_argument("--demo", action="store_true",
                   help="no dongle needed: replay real recorded signals")
    p.add_argument("--region", default="us", choices=sorted(bandplan.REGIONS),
                   help="which bands to listen on (default: us)")
    p.add_argument("--host", default="127.0.0.1",
                   help="address to serve the page on; use 0.0.0.0 to open it "
                        "from a phone on the same network (default: this computer only)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--no-browser", action="store_true",
                   help="do not open the page in a browser at startup")
    p.add_argument("--rtl433", metavar="PATH", help="path to the rtl_433 program")
    p.add_argument("--device", metavar="INDEX",
                   help="which dongle to use if several are plugged in (rtl_433 -d)")
    p.add_argument("--check", action="store_true",
                   help="report whether the rtl_433 decoder was found, then exit")
    p.add_argument("--run-for", type=float, metavar="SECONDS", help=argparse.SUPPRESS)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p.parse_args(argv)


def lan_address() -> str | None:
    """This computer's address on the local network, for the phone hint."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent for UDP connect
            return s.getsockname()[0]
    except OSError:
        return None


def main(argv=None) -> int:
    args = parse_args(argv)

    if args.check:
        binary = find_rtl433(args.rtl433)
        if not binary:
            print("rtl_433 decoder: NOT FOUND")
            return 1
        print(f"rtl_433 decoder: {binary}")
        print(f"log output supported: {supports_log_output(binary)}")
        return 0

    plan = bandplan.plan(args.region)
    tracker = Tracker()
    hub = Hub(tracker, plan, args.region, args.demo)
    if args.demo:
        receiver = DemoReceiver(plan, hub.on_message, hub.on_status)
    else:
        receiver = Receiver(plan, hub.on_message, hub.on_status,
                            binary=args.rtl433, device=args.device)

    try:
        httpd = serve(hub, args.host, args.port)
    except OSError as e:
        print(f"Could not open port {args.port}: {e}\n"
              f"Something else may be using it. Try: --port {args.port + 1}")
        return 1

    url = f"http://localhost:{args.port}/"
    print(f"What's In The Air {__version__}" + ("  (demo data)" if args.demo else ""))
    print(f"Open this page in your browser:  {url}")
    if args.host not in ("127.0.0.1", "localhost"):
        ip = lan_address()
        if ip:
            print(f"From a phone on the same Wi-Fi: http://{ip}:{args.port}/")
    print("Leave this window open while you use it. Close it (or press Ctrl+C) to stop.")

    receiver.start()
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    if not args.no_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()

    deadline = time.monotonic() + args.run_for if args.run_for else None
    try:
        while deadline is None or time.monotonic() < deadline:
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        receiver.stop()
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
