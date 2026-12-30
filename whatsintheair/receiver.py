"""Run rtl_433 and hand its decodes to the rest of the app.

The receiver takes turns between bands (see bands.py for why): start rtl_433
on one band, read what it decodes for that band's dwell time, stop it, move
to the next.

rtl_433 writes one JSON object per decode to stdout with ``-F json``. From
release 23.11 on, its own messages (including "no dongle" errors) are only
printed when ``-F log`` is also given; older versions such as Debian 12's
22.11 always print them and reject ``-F log``. So the help text is checked
once and ``-F log`` is added only where it exists. Which stream the log lines
use also varies by version, so both are read the same way. stdout and stderr
are unbuffered in rtl_433, so lines arrive as they happen even through a pipe.

Messages this module looks for, quoted from rtl_433's src/sdr.c:

* ``No supported devices found.``        (no usable dongle)
* ``Failed to open rtlsdr device #0.``   (dongle busy or blocked)
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from . import bands as bandplan

PKG_DIR = Path(__file__).resolve().parent
# PyInstaller unpacks bundled files under sys._MEIPASS.
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", PKG_DIR.parent))
BINARY_NAMES = ("rtl_433-rtlsdr", "rtl_433")  # the Windows zip ships both

RETRY_S = 5
SETTLE_S = 2.0  # a decoder that survives this long has opened the dongle

NO_DONGLE = (
    "No radio dongle found. Plug in an RTL-SDR USB dongle and this page will "
    "pick it up within a few seconds."
)
NO_DONGLE_WINDOWS = (
    " On Windows the dongle also needs the WinUSB driver, installed once with "
    "the free Zadig tool (see the README)."
)
BUSY = (
    "The radio dongle is plugged in but could not be opened. Another radio "
    "program may be using it. On Linux, USB permissions or the built-in TV "
    "tuner driver can also block it (see the README). Retrying."
)
NO_DECODER = (
    "The rtl_433 decoder was not found. The Windows download includes it; on "
    "Linux or a Raspberry Pi install it with: sudo apt install rtl-433"
)


def find_rtl433(explicit: str | None = None) -> str | None:
    """Locate the rtl_433 program: flag, env var, bundled copy, then PATH."""
    candidates: list[Path | str] = []
    if explicit:
        candidates.append(explicit)
    if os.environ.get("WITA_RTL433"):
        candidates.append(os.environ["WITA_RTL433"])
    exe = ".exe" if os.name == "nt" else ""
    for folder in (BUNDLE_DIR / "bin", PKG_DIR / "bin", Path(sys.executable).parent / "bin"):
        candidates += [folder / f"{name}{exe}" for name in BINARY_NAMES]
    for c in candidates:
        if Path(c).is_file():
            return str(c)
    for name in BINARY_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def supports_log_output(binary: str) -> bool:
    """True if this rtl_433 has the ``-F log`` output (release 23.11 and later)."""
    try:
        out = subprocess.run([binary, "-h"], capture_output=True, text=True,
                             errors="replace", timeout=10, stdin=subprocess.DEVNULL,
                             creationflags=_no_window())
    except (OSError, subprocess.SubprocessError):
        return False
    return "-F log" in out.stdout + out.stderr


def _no_window() -> int:
    """Popen flags for Windows.

    Normally the app is a console program and rtl_433 shares its console, so
    no extra window appears and closing the console (or Ctrl+C) stops rtl_433
    along with the app. Only when there is no console at all is the decoder
    started hidden, so that one does not pop up.
    """
    if os.name != "nt":
        return 0
    try:
        import ctypes
        has_console = ctypes.windll.kernel32.GetConsoleWindow() != 0
    except Exception:
        has_console = True
    return 0 if has_console else subprocess.CREATE_NO_WINDOW


def command(binary: str, band: bandplan.Band, device: str | None = None,
            log_output: bool = True) -> list[str]:
    cmd = [binary, "-F", "json"]
    if log_output:
        cmd += ["-F", "log"]
    cmd += ["-M", "level", "-M", "protocol", "-C", "si"]
    if device:
        cmd += ["-d", device]
    return cmd + bandplan.rtl433_args(band)


class Receiver(threading.Thread):
    """Takes turns running rtl_433 on each band; reports decodes and status."""

    def __init__(self, plan: list[bandplan.Band], on_message: Callable[[dict], None],
                 on_status: Callable[[dict], None], binary: str | None = None,
                 device: str | None = None):
        super().__init__(daemon=True, name="receiver")
        self.plan = plan
        self.on_message = on_message
        self.on_status = on_status
        self.binary = binary
        self.device = device
        self._halt = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._problem: tuple[str, str] | None = None
        self._log_tail: list[str] = []

    def stop(self) -> None:
        self._halt.set()
        self._kill()

    def _kill(self) -> None:
        proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def _status(self, state: str, message: str, band: bandplan.Band | None = None) -> None:
        self.on_status({
            "state": state,
            "message": message,
            "band": band.key if band else None,
        })

    def run(self) -> None:
        log_output: bool | None = None
        probed = None
        index = 0
        while not self._halt.is_set():
            binary = find_rtl433(self.binary)
            if not binary:
                self._status("no_decoder", NO_DECODER)
                self._halt.wait(RETRY_S)
                continue
            if binary != probed:
                log_output = supports_log_output(binary)
                probed = binary
            band = self.plan[index % len(self.plan)]
            try:
                healthy = self._listen(binary, band, bool(log_output))
            except OSError as e:
                self._status("error", f"Could not start the decoder: {e}")
                healthy = False
            if self._halt.is_set():
                break
            if healthy:
                index += 1
            else:
                self._halt.wait(RETRY_S)

    def _listen(self, binary: str, band: bandplan.Band, log_output: bool) -> bool:
        """Run the decoder on one band for its dwell time. False if it failed."""
        self._problem = None
        self._log_tail = []
        self._proc = proc = subprocess.Popen(
            command(binary, band, self.device, log_output),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", creationflags=_no_window(),
            cwd=str(Path(binary).resolve().parent),  # so Windows finds the DLLs beside it
        )
        readers = [
            threading.Thread(target=self._pump, args=(proc.stdout, self.handle_line), daemon=True),
            threading.Thread(target=self._pump, args=(proc.stderr, self.handle_line), daemon=True),
        ]
        for t in readers:
            t.start()

        started = time.monotonic()
        announced = False
        # With a single band there is nothing to hop to: stay until it exits.
        dwell = band.dwell_s if len(self.plan) > 1 else None
        while not self._halt.is_set():
            try:
                proc.wait(timeout=0.25)
                break  # the decoder exited by itself
            except subprocess.TimeoutExpired:
                pass
            elapsed = time.monotonic() - started
            if not announced and elapsed >= SETTLE_S:
                self._status("listening", f"Listening on {band.label} for {band.what}.", band)
                announced = True
            if dwell is not None and elapsed >= dwell:
                self._finish(proc, readers)
                return True

        if self._halt.is_set():
            self._finish(proc, readers)
            return True
        self._finish(proc, readers)
        state, message = self._problem or (
            "error",
            "The decoder stopped unexpectedly"
            + (f": {self._log_tail[-1]}" if self._log_tail else ".")
            + " Retrying.",
        )
        self._status(state, message)
        return False

    def _finish(self, proc: subprocess.Popen, readers: list[threading.Thread]) -> None:
        """Stop the decoder if it is still running and tidy up its pipes."""
        self._kill()
        for t in readers:
            t.join(timeout=2)
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass

    @staticmethod
    def _pump(stream, handler) -> None:
        try:
            for line in stream:
                handler(line)
        except ValueError:
            pass  # stream closed while reading

    def handle_line(self, line: str) -> None:
        """One line of rtl_433 output, from either stream.

        Decodes are JSON objects. Everything else is a log message; which
        stream those arrive on differs by version (25.12 prints ``-F log``
        lines on stdout, 22.11 and current development builds on stderr), so
        both streams come through here.
        """
        line = line.strip()
        if line.startswith("{"):
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                msg = None
            if isinstance(msg, dict) and "model" in msg:
                self.on_message(msg)
                return
        self.handle_log(line)

    def handle_log(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        self._log_tail = (self._log_tail + [line])[-5:]
        if "No supported devices found" in line:
            extra = NO_DONGLE_WINDOWS if os.name == "nt" else ""
            self._problem = ("no_dongle", NO_DONGLE + extra)
        elif "Failed to open" in line or "usb_claim_interface" in line \
                or "usb_open error" in line:
            self._problem = ("busy", BUSY)


class DemoReceiver(threading.Thread):
    """Replays recorded rtl_433 output so the app can be tried with no dongle.

    The lines in ``demo.jsonl`` are real decodes of rtl_433's public sample
    recordings, not invented data.
    """

    def __init__(self, plan: list[bandplan.Band], on_message, on_status,
                 path: Path | None = None, pace: tuple[float, float] = (0.6, 2.5),
                 seed: int | None = None):
        super().__init__(daemon=True, name="demo-receiver")
        self.plan = plan
        self.on_message = on_message
        self.on_status = on_status
        self.path = path or PKG_DIR / "demo.jsonl"
        self.pace = pace
        self._rng = random.Random(seed)
        self._halt = threading.Event()

    def stop(self) -> None:
        self._halt.set()

    def run(self) -> None:
        lines = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        by_band: dict[str | None, list[dict]] = {}
        for msg in lines:
            freq = msg.get("freq", msg.get("freq1"))
            band = bandplan.nearest(self.plan, freq) if freq else None
            by_band.setdefault(band.key if band else None, []).append(msg)
        while not self._halt.is_set():
            # Walk the bands in hop order, like a real dongle would.
            for band in [*self.plan, None]:
                msgs = by_band.get(band.key if band else None, [])[:]
                if not msgs:
                    continue
                self._rng.shuffle(msgs)
                if band:
                    self.on_status({
                        "state": "demo",
                        "message": f"Demo: replaying recordings of {band.what}.",
                        "band": band.key,
                    })
                for msg in msgs:
                    if self._halt.is_set():
                        return
                    self.on_message(dict(msg))
                    self._halt.wait(self._rng.uniform(*self.pace))
