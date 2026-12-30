"""A stand-in for rtl_433 so the receiver can be tested without a radio.

It accepts the options the app passes and behaves according to FAKE_MODE:

* ``ok``        prints one decode every 0.1 s on the requested frequency
* ``nodongle``  prints rtl_433's "no dongle" message and exits, like the
                real program does when no RTL-SDR is plugged in
* ``logstdout`` like nodongle, but writes the message to stdout the way
                rtl_433 25.12 does with ``-F log``
"""

import json
import os
import sys
import time


def main() -> int:
    args = sys.argv[1:]
    mode = os.environ.get("FAKE_MODE", "ok")
    freq = 433.92
    if "-f" in args:
        freq = float(args[args.index("-f") + 1].rstrip("M"))
    print("rtl_433 version fake", file=sys.stderr, flush=True)
    if mode == "nodongle":
        print("No supported devices found.", file=sys.stderr, flush=True)
        return 2
    if mode == "logstdout":
        print("SDR: No supported devices found.", flush=True)
        return 2
    n = 0
    while True:
        print(json.dumps({"model": "Fake-Thermo", "id": int(freq), "temperature_C": 20 + n,
                          "freq": freq, "snr": 20.0}), flush=True)
        n += 1
        time.sleep(0.1)


if __name__ == "__main__":
    sys.exit(main())
