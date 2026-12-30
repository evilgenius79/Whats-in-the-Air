"""Band plans: where one dongle listens, and for how long.

One RTL-SDR can only hear a slice of spectrum at a time, so the app takes
turns: it runs the decoder on one band for a while, stops it, and starts it on
the next.

Why the app does the hopping instead of rtl_433: rtl_433 can hop by itself
(several ``-f`` options plus ``-H``), but in every released version up to
25.12 the sample rate ``-s`` is one global setting, and naming any frequency
above 800 MHz silently raises it to 1 MS/s for all of them (src/rtl_433.c,
"If the frequency is above 800MHz sample at 1MS/s"). A sample rate per
frequency only exists in unreleased development builds. Restarting the decoder
per band costs a second or two and gives each band its own settings on every
version, including the 22.11 that Debian 12 and Raspberry Pi OS ship.

The dwell times are a starting point, not a measured optimum. Longer stays
catch slow sensors (many report once a minute); shorter stays keep the other
bands from going unheard.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class Band:
    key: str
    freq_mhz: float
    sample_rate: str  # passed to rtl_433 -s, e.g. "250k"
    dwell_s: int
    label: str  # short name for the dial
    what: str  # plain-English description of what talks here

    def as_dict(self) -> dict:
        return asdict(self)


# United States / Canada (ITU region 2).
US = [
    Band("433", 433.92, "250k", 60, "433 MHz",
         "weather stations, thermometers and home sensors"),
    Band("315", 315.0, "250k", 45, "315 MHz",
         "car tire sensors and some remotes"),
    # 1000k is rtl_433's own default above 800 MHz. Water and power meters
    # hop all over 902-928 MHz, so a 1 MHz window only hears some of their
    # bursts; a dedicated meter listener is a later step.
    Band("915", 915.0, "1000k", 45, "915 MHz",
         "newer weather stations, sensors and some utility meters"),
]

# Europe and most of Africa/Middle East (ITU region 1).
EU = [
    Band("433", 433.92, "250k", 60, "433 MHz",
         "weather stations, thermometers, tire sensors and remotes"),
    Band("868", 868.3, "1000k", 45, "868 MHz",
         "newer weather stations, sensors and heating controls"),
]

REGIONS = {"us": US, "eu": EU}


def plan(region: str) -> list[Band]:
    try:
        return REGIONS[region.lower()]
    except KeyError:
        raise ValueError(f"unknown region {region!r}; choose one of {sorted(REGIONS)}")


def rtl433_args(band: Band) -> list[str]:
    """rtl_433 arguments that park it on one band."""
    return ["-f", f"{band.freq_mhz}M", "-s", band.sample_rate]


def nearest(bands: list[Band], freq_mhz: float) -> Band | None:
    """The band whose centre is closest to ``freq_mhz`` (within 5 MHz)."""
    best = min(bands, key=lambda b: abs(b.freq_mhz - freq_mhz), default=None)
    if best is None or abs(best.freq_mhz - freq_mhz) > 5:
        return None
    return best
