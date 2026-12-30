"""Regenerate the demo and test data from rtl_433's public sample recordings.

Usage:
    python tools/make_samples.py /path/to/rtl_433 /path/to/rtl_433_tests/tests

Every line written is a real rtl_433 decode of a real recording from
https://github.com/merbanan/rtl_433_tests, produced with the same options the
app passes to rtl_433. Nothing is invented. The "time" field is dropped
because the app timestamps messages itself.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# (glob under the tests folder, how many distinct decodes to keep per file)
PICKS = [
    ("acurite/Acurite_5-n-1/*.cu8", 2),
    ("acurite/Acurite_592TXR/*.cu8", 1),
    ("acurite/Acurite_Atlas/**/*.cu8", 1),
    ("ambient_weather/01/*.cu8", 3),
    ("ambient_weather/04/*.cu8", 1),
    ("bresser_5in1/**/*.cu8", 1),
    ("Toyota_TPMS/02/*.cu8", 1),
    ("Ford_TPMS/**/*.cu8", 1),
    ("Schrader/01/gfile02*.cu8", 1),
    ("chrysler_car_remote/01/*.cu8", 1),
    ("Neptune-R900/01/g018*.cu8", 1),
    ("KIDDE_RF-SM-DC/**/*.cu8", 1),
    ("Byron-BY101/**/*.cu8", 1),
]


def decode(rtl433: str, capture: Path) -> list[dict]:
    out = subprocess.run(
        [rtl433, "-F", "json", "-M", "level", "-M", "protocol", "-C", "si", "-r", str(capture)],
        capture_output=True, text=True, timeout=120,
    ).stdout
    msgs = []
    for line in out.splitlines():
        if line.startswith("{"):
            msg = json.loads(line)
            msg.pop("time", None)
            if "model" in msg:
                msgs.append(msg)
    return msgs


def main() -> int:
    rtl433, tests = sys.argv[1], Path(sys.argv[2])
    seen: set[str] = set()
    rows: list[tuple[str, dict]] = []
    for pattern, keep in PICKS:
        for capture in sorted(tests.glob(pattern)):
            kept = 0
            for msg in decode(rtl433, capture):
                # One line per distinct payload; ignore signal-level jitter.
                ident = json.dumps({k: v for k, v in msg.items()
                                    if k not in ("rssi", "snr", "noise", "freq", "freq1", "freq2")},
                                   sort_keys=True)
                if ident in seen:
                    continue
                seen.add(ident)
                rows.append((str(capture.relative_to(tests)), msg))
                kept += 1
                if kept >= keep:
                    break
    lines = [json.dumps(m, separators=(",", ":")) for _, m in rows]
    (ROOT / "whatsintheair" / "demo.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (ROOT / "tests" / "samples" / "decodes.jsonl").write_text(
        "\n".join(json.dumps({"source": src, "msg": m}, separators=(",", ":")) for src, m in rows) + "\n",
        encoding="utf-8")
    print(f"{len(rows)} decodes from {len({s for s, _ in rows})} recordings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
