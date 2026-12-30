"""Remember what has been heard and decide what is worth saying.

Sensors repeat themselves constantly (a thermometer may transmit every 16
seconds, usually three copies at a time). Printing every message would bury
the interesting ones, so the tracker keeps one record per device and only
adds a line to the feed when something a person would care about happens:

* a device is heard for the first time ("new")
* a device is heard again after a long silence ("back")
* a reading moved noticeably ("update"), at most once every few minutes
* something happened: a button, a doorbell, a door ("action")
"""

from __future__ import annotations

import itertools
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from . import describe

BACK_AFTER_S = 15 * 60       # silence before "is back"
UPDATE_EVERY_S = 10 * 60     # minimum gap between "now reads" lines per device
ACTION_COLLAPSE_S = 4        # repeats of one button press are one event
TEMP_STEP_C = 1.0            # a reading "moved" if it changed by this much
TIRE_STEP_KPA = 14.0         # about 2 psi
WIND_STEP_KMH = 8.0
ACTION_KINDS = {"remote", "doorbell", "alarm", "motion", "contact"}
UNITS = ("us", "metric")


@dataclass
class Device:
    key: str
    kind: str
    model: str
    first_seen: float
    last_seen: float
    count: int = 0
    msg: dict = field(default_factory=dict)
    freq_mhz: float | None = None
    snr: float | None = None
    last_said: float = 0.0
    said: describe.Readings | None = None

    def public(self) -> dict:
        r = describe.readings(self.msg, self.kind)
        return {
            "key": self.key,
            "kind": self.kind,
            "noun": describe.noun(self.msg, self.kind),
            "label": describe.label(self.msg, self.kind),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "count": self.count,
            "freq_mhz": self.freq_mhz,
            "snr": self.snr,
            "battery_low": r.battery_low,
            "reading": {u: describe.reading_text(r, u) for u in UNITS},
        }


def device_key(msg: dict) -> str:
    return "|".join(str(msg.get(k, "")) for k in ("model", "id", "channel"))


def message_freq(msg: dict) -> float | None:
    """Frequency in MHz. FSK decodes carry freq1/freq2 instead of freq."""
    for k in ("freq", "freq1"):
        v = msg.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    return None


def _moved(kind: str, now: describe.Readings, before: describe.Readings | None) -> bool:
    if before is None:
        return False
    pairs = (
        (now.temp_c, before.temp_c, TEMP_STEP_C),
        (now.tire_kpa, before.tire_kpa, TIRE_STEP_KPA),
        (now.wind_kmh, before.wind_kmh, WIND_STEP_KMH),
    )
    if any(a is not None and b is not None and abs(a - b) >= step for a, b, step in pairs):
        return True
    if now.meter_reading is not None and before.meter_reading is not None:
        return now.meter_reading != before.meter_reading
    return now.contact_open != before.contact_open


class Tracker:
    def __init__(self, feed_size: int = 300, clock=time.time):
        self._clock = clock
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self.devices: dict[str, Device] = {}
        self.feed: deque[dict] = deque(maxlen=feed_size)
        self.messages = 0

    def ingest(self, msg: dict) -> tuple[dict, dict | None]:
        """Record one rtl_433 message.

        Returns ``(device, event)``; ``event`` is None when the message is a
        routine repeat that does not earn a feed line.
        """
        if not isinstance(msg, dict) or "model" not in msg:
            raise ValueError("not an rtl_433 device message")
        now = self._clock()
        with self._lock:
            self.messages += 1
            key = device_key(msg)
            dev = self.devices.get(key)
            change = None
            if dev is None:
                kind = describe.classify(msg)
                dev = Device(key, kind, str(msg["model"]), now, now)
                self.devices[key] = dev
                change = "action" if kind in ACTION_KINDS else "new"
            else:
                gap = now - dev.last_seen
                r = describe.readings(msg, dev.kind)
                if dev.kind == "contact":
                    # Door sensors also send heartbeats; only a change of
                    # state is news.
                    if _moved(dev.kind, r, dev.said):
                        change = "action"
                elif dev.kind in ACTION_KINDS:
                    # A press is sent several times; one burst is one event.
                    if gap > ACTION_COLLAPSE_S:
                        change = "action"
                elif gap >= BACK_AFTER_S:
                    change = "back"
                elif now - dev.last_said >= UPDATE_EVERY_S and _moved(dev.kind, r, dev.said):
                    change = "update"

            previous = dev.said
            dev.msg = msg
            dev.count += 1
            dev.last_seen = now
            freq = message_freq(msg)
            if freq is not None:
                dev.freq_mhz = freq
            if isinstance(msg.get("snr"), (int, float)):
                dev.snr = float(msg["snr"])

            event = None
            if change:
                event = {
                    "id": next(self._ids),
                    "ts": now,
                    "key": key,
                    "kind": dev.kind,
                    "change": change,
                    "label": describe.label(msg, dev.kind),
                    "text": {u: describe.headline(msg, dev.kind, change, u, previous)
                             for u in UNITS},
                }
                dev.last_said = now
                dev.said = describe.readings(msg, dev.kind)
                self.feed.append(event)
            return dev.public(), event

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "messages": self.messages,
                "devices": [d.public() for d in self.devices.values()],
                "feed": list(self.feed),
            }
