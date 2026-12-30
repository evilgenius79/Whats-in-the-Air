"""Turn one rtl_433 message into something a non-radio person can read.

rtl_433 emits one JSON object per decoded transmission. The field names used
here come from rtl_433's docs/DATA_FORMAT.md (``model``, ``type``, ``id``,
``channel``, ``battery_ok``, ``temperature_C``, ``humidity``, ``wind_*``,
``rain_*``, ``pressure_*``, ``contact_open`` ...) and from real decodes of its
sample recordings (see tests/samples).

Nothing here guesses beyond the message: a tire sensor's ``model`` names the
sensor protocol, not the car, so it is described as "Toyota-type", and a
thermometer is never called "outdoor" because the message does not say.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# --------------------------------------------------------------------------
# Kinds of thing
# --------------------------------------------------------------------------

KINDS = {
    # key: (singular noun, plural label for the tally)
    "weather": ("weather station", "Weather stations"),
    "thermometer": ("thermometer", "Thermometers"),
    "tire": ("car tire sensor", "Car tire sensors"),
    "remote": ("remote or key fob", "Remotes and key fobs"),
    "meter": ("utility meter", "Utility meters"),
    "doorbell": ("doorbell", "Doorbells"),
    "alarm": ("smoke or safety alarm", "Smoke and safety alarms"),
    "contact": ("door or window sensor", "Door and window sensors"),
    "motion": ("motion sensor", "Motion sensors"),
    "leak": ("water leak sensor", "Water leak sensors"),
    "other": ("gadget", "Other gadgets"),
}

_METER_MODEL = re.compile(
    r"(R900|\bERT\b|\bSCM\b|\bIDM\b|NETIDM|(?<!o)Meter|Badger|Itron|Sensus|Apator|"
    r"Kamstrup|Diehl|Sparsnas|LandisGyr|Wmbus|M-?Bus|EcoEye|Blueline|CurrentCost|Efergy)",
    re.I,
)
# "(?<!o)Meter" keeps thermometer, hygrometer and barometer out of the meters.
_WATER_METER = re.compile(r"(R900|Badger|Apator|Arad|Baylan|Water)", re.I)
_REMOTE_MODEL = re.compile(r"(Remote|Keyfob|Key-?fob|KeeLoq|HCS\d|Garage|Gate|Somfy|Fan\b)", re.I)
_DOORBELL_MODEL = re.compile(r"(Doorbell|Byron|Chime|Honeywell-ActivLink)", re.I)
_ALARM_MODEL = re.compile(r"(Smoke|Kidde|FirstAlert|Cavius|\bCO\b|Carbon)", re.I)
_MOTION_MODEL = re.compile(r"(PIR|Motion)", re.I)
_LEAK_MODEL = re.compile(r"(Leak|Flood)", re.I)
_CONTACT_MODEL = re.compile(r"(Contact|Door|Window|Reed)", re.I)

_METER_FIELDS = (
    "consumption", "consumption_data", "volume_m3", "volume_gal", "volume_ft3",
    "energy_kWh", "total_kWh", "total_m3", "current_reading",
)
_BUTTON_FIELDS = ("button", "button_str", "button_code", "button_id", "cmd", "command")


def classify(msg: dict) -> str:
    """Pick the kind of device from the fields a message carries."""
    model = str(msg.get("model", ""))
    subtype = str(msg.get("subtype", ""))
    names = f"{model} {subtype}"

    if msg.get("type") == "TPMS" or "TPMS" in model.upper():
        return "tire"
    if any(f in msg for f in _METER_FIELDS) or _METER_MODEL.search(model):
        return "meter"
    if _ALARM_MODEL.search(names):
        return "alarm"
    if _DOORBELL_MODEL.search(names):
        return "doorbell"
    if _LEAK_MODEL.search(names):
        return "leak"
    if _MOTION_MODEL.search(names) or "motion" in msg:
        return "motion"
    if "contact_open" in msg:
        return "contact"
    if any(k.startswith(("wind_", "rain_")) for k in msg):
        return "weather"
    if _first(msg, _TEMP_KEY) is not None or "humidity" in msg:
        return "thermometer"
    if any(f in msg for f in _BUTTON_FIELDS) or _REMOTE_MODEL.search(names):
        return "remote"
    if _CONTACT_MODEL.search(names):
        return "contact"
    return "other"


# --------------------------------------------------------------------------
# Readings, normalised to SI so display units are a presentation choice
# --------------------------------------------------------------------------

_TEMP_KEY = re.compile(r"^temperature(_\d+)?_([CF])$")
_COMPASS = [
    "north", "north-northeast", "northeast", "east-northeast",
    "east", "east-southeast", "southeast", "south-southeast",
    "south", "south-southwest", "southwest", "west-southwest",
    "west", "west-northwest", "northwest", "north-northwest",
]


def _first(msg: dict, pattern: re.Pattern):
    for key in msg:
        m = pattern.match(key)
        if m and _num(msg[key]) is not None:
            return key, m
    return None


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


@dataclass
class Readings:
    temp_c: float | None = None
    humidity: float | None = None
    tire_kpa: float | None = None
    baro_hpa: float | None = None
    wind_kmh: float | None = None
    gust_kmh: float | None = None
    wind_dir: float | None = None
    rain_mm: float | None = None
    moisture: float | None = None
    battery_low: bool = False
    contact_open: bool | None = None
    button: str | None = None
    meter_reading: float | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, False)}


def readings(msg: dict, kind: str | None = None) -> Readings:
    kind = kind or classify(msg)
    r = Readings()

    hit = _first(msg, _TEMP_KEY)
    if hit:
        key, m = hit
        v = float(msg[key])
        r.temp_c = v if m.group(2) == "C" else (v - 32) * 5 / 9

    r.humidity = _num(msg.get("humidity"))
    r.moisture = _num(msg.get("moisture"))

    # Pressure means tire pressure on a tire sensor and air pressure elsewhere.
    kpa = None
    for key, factor in (("pressure_kPa", 1.0), ("pressure_PSI", 6.894757),
                        ("pressure_bar", 100.0), ("pressure_hPa", 0.1)):
        v = _num(msg.get(key))
        if v is not None:
            kpa = v * factor
            break
    if kpa is not None:
        if kind == "tire":
            r.tire_kpa = kpa
        else:
            r.baro_hpa = kpa * 10

    for attr, stem in (("wind_kmh", "wind_avg"), ("gust_kmh", "wind_max")):
        for unit, factor in (("km_h", 1.0), ("m_s", 3.6), ("mi_h", 1.609344)):
            v = _num(msg.get(f"{stem}_{unit}"))
            if v is not None:
                setattr(r, attr, v * factor)
                break
    r.wind_dir = _num(msg.get("wind_dir_deg"))

    for key, factor in (("rain_mm", 1.0), ("rain_in", 25.4)):
        v = _num(msg.get(key))
        if v is not None:
            r.rain_mm = v * factor
            break

    # battery_ok is 0 (empty) to 1 (full); binary sensors send exactly 0 or 1.
    b = _num(msg.get("battery_ok"))
    r.battery_low = b is not None and b < 0.25

    if "contact_open" in msg and _num(msg["contact_open"]) is not None:
        r.contact_open = bool(msg["contact_open"])

    if isinstance(msg.get("button_str"), str):
        r.button = msg["button_str"]

    if kind == "meter":
        for f in _METER_FIELDS:
            v = _num(msg.get(f))
            if v is not None:
                r.meter_reading = v
                break
    return r


# --------------------------------------------------------------------------
# Words
# --------------------------------------------------------------------------

def _temp(c: float, units: str) -> str:
    return f"{c * 9 / 5 + 32:.0f}°F" if units == "us" else f"{c:.1f}°C"


def _speed(kmh: float, units: str) -> str:
    return f"{kmh / 1.609344:.0f} mph" if units == "us" else f"{kmh:.0f} km/h"


def _tire(kpa: float, units: str) -> str:
    return f"{kpa / 6.894757:.0f} psi" if units == "us" else f"{kpa:.0f} kPa"


def _rain(mm: float, units: str) -> str:
    return f"{mm / 25.4:.2f} in" if units == "us" else f"{mm:.1f} mm"


def compass(deg: float) -> str:
    return _COMPASS[int((deg % 360) / 22.5 + 0.5) % 16]


def reading_text(r: Readings, units: str = "us") -> str:
    """The readings as a short phrase, e.g. '80°F, 74% humidity'."""
    parts: list[str] = []
    if r.tire_kpa is not None:
        parts.append(_tire(r.tire_kpa, units))
    if r.temp_c is not None:
        parts.append(_temp(r.temp_c, units))
    if r.humidity is not None:
        parts.append(f"{r.humidity:.0f}% humidity")
    if r.wind_kmh is not None:
        wind = f"wind {_speed(r.wind_kmh, units)}"
        if r.wind_dir is not None and r.wind_kmh >= 1:
            wind += f" from the {compass(r.wind_dir)}"
        parts.append(wind)
    if r.gust_kmh is not None and (r.wind_kmh is None or r.gust_kmh > r.wind_kmh + 1):
        parts.append(f"gusts to {_speed(r.gust_kmh, units)}")
    if r.rain_mm is not None:
        parts.append(f"rain gauge at {_rain(r.rain_mm, units)}")
    if r.moisture is not None:
        parts.append(f"{r.moisture:.0f}% soil moisture")
    if r.baro_hpa is not None:
        parts.append(f"{r.baro_hpa / 33.8639:.2f} inHg" if units == "us"
                     else f"{r.baro_hpa:.0f} hPa")
    if r.contact_open is not None:
        parts.append("open" if r.contact_open else "closed")
    if r.meter_reading is not None:
        parts.append(f"reading {r.meter_reading:,.0f}")
    return ", ".join(parts)


def noun(msg: dict, kind: str) -> str:
    """A more specific noun than the kind's default, when the message allows."""
    model = str(msg.get("model", ""))
    if kind == "meter" and _WATER_METER.search(model):
        return "water meter"
    if kind == "thermometer":
        if re.search(r"Pool", model, re.I):
            return "pool thermometer"
        if re.search(r"BBQ|Grill|Meat", model, re.I):
            return "grill thermometer"
        if "moisture" in msg:
            return "soil sensor"
    if kind == "remote" and re.search(r"Car|Chrysler|Astrostart|Compustar|Audiovox|Nidec", model, re.I):
        return "car remote"
    return KINDS[kind][0]


def pretty_model(model: str) -> str:
    """'Acurite-5n1' -> 'Acurite 5n1'."""
    return re.sub(r"[-_]+", " ", str(model)).strip()


def label(msg: dict, kind: str) -> str:
    """The small print under a headline: what rtl_433 identified it as."""
    bits = [pretty_model(msg.get("model", "unknown"))]
    if kind == "tire":
        bits[0] += " type"
    if msg.get("id") not in (None, ""):
        bits.append(f"ID {msg['id']}")
    if msg.get("channel") not in (None, ""):
        bits.append(f"channel {msg['channel']}")
    return ", ".join(bits)


def _a(noun_phrase: str) -> str:
    return ("an " if noun_phrase[:1].lower() in "aeiou" else "a ") + noun_phrase


def headline(msg: dict, kind: str, change: str, units: str = "us",
             previous: Readings | None = None) -> str:
    """One sentence for the feed.

    ``change`` is "new" (first time heard), "back" (heard again after a long
    gap), "update" (a reading moved) or "action" (something happened: a button
    press, a doorbell, a door opening).
    """
    r = readings(msg, kind)
    what = noun(msg, kind)
    values = reading_text(r, units)
    tail = " Its battery is low." if r.battery_low and change == "new" else ""

    if kind == "remote":
        if r.button:
            return f"Someone pressed {r.button} on {_a(what)}."
        return f"Someone pressed a button on {_a(what)}."
    if kind == "doorbell":
        return "A doorbell rang."
    if kind == "alarm":
        return f"{_a(what).capitalize()} sent a signal."
    if kind == "motion":
        return "A motion sensor saw movement."
    if kind == "contact" and r.contact_open is not None:
        return f"A door or window sensor reported {'open' if r.contact_open else 'closed'}."

    if change == "new":
        if kind == "tire":
            return f"A car tire sensor checked in: {values}.{tail}" if values \
                else f"A car tire sensor checked in.{tail}"
        if kind == "other":
            return f"Heard a gadget this app has no words for yet: {pretty_model(msg.get('model', 'unknown'))}."
        return f"Found {_a(what)}: {values}.{tail}" if values else f"Found {_a(what)}.{tail}"
    if change == "back":
        lead = f"{_a(what).capitalize()} heard earlier is back"
        return f"{lead}: {values}." if values else f"{lead}."

    # update
    if previous is not None and r.temp_c is not None and previous.temp_c is not None \
            and kind in ("thermometer", "weather"):
        return (f"{_a(what).capitalize()} now reads {values} "
                f"(was {_temp(previous.temp_c, units)}).")
    return f"{_a(what).capitalize()} now reads {values}." if values \
        else f"{_a(what).capitalize()} reported in."
