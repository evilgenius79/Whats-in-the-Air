"""Download the official rtl_433 Windows build and put it in ./bin.

Usage:
    python tools/fetch_rtl433_windows.py            # pinned release
    python tools/fetch_rtl433_windows.py 25.12      # a specific release

The Windows download of What's In The Air bundles rtl_433 so a new user has
one file to run. This script fetches it from rtl_433's own GitHub releases.

Which file, and why: rtl_433 publishes several Windows zips. Its release
script (.ci/scripts/do_sysroot.sh) builds ``rtl_433_64bit_static.exe`` with
libusb and librtlsdr 2.0.2 linked in, so it needs no DLLs beside it, and
librtlsdr 2.0 is the line with RTL-SDR Blog V4 support. The MSVC zip instead
takes rtlsdr.dll from a 2021 PothosSDR build, which predates the V4 dongle.
So the static 64-bit build is preferred, then the static 32-bit one (it also
runs on 64-bit Windows), then the MSVC build with its DLLs.
"""

from __future__ import annotations

import io
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"
PINNED = "25.12"
BASE = "https://github.com/merbanan/rtl_433/releases/download"

# (zip name, program inside it, also copy the DLLs beside it)
CHOICES = [
    ("rtl_433-win-x64-{v}.zip", "rtl_433_64bit_static.exe", False),
    ("rtl_433-win-x32-{v}.zip", "rtl_433_32bit_static.exe", False),
    ("rtl_433-win-msvc-x64-{v}.zip", "rtl_433-rtlsdr.exe", True),
]


def download(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def main() -> int:
    version = sys.argv[1] if len(sys.argv) > 1 else PINNED
    for zip_name, program, with_dlls in CHOICES:
        name = zip_name.format(v=version)
        url = f"{BASE}/{version}/{name}"
        print(f"Trying {url}")
        data = download(url)
        if data is None:
            print("  not published for this release")
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            print("  contains:", ", ".join(sorted(names)))
            member = next((n for n in names if Path(n).name == program), None)
            if member is None:
                print(f"  {program} is not inside, skipping")
                continue
            if BIN.exists():
                shutil.rmtree(BIN)
            BIN.mkdir()
            (BIN / "rtl_433.exe").write_bytes(z.read(member))
            copied = ["rtl_433.exe"]
            if with_dlls:
                for n in names:
                    base = Path(n).name
                    if base.lower().endswith(".dll") and base.lower() != "soapysdr.dll":
                        (BIN / base).write_bytes(z.read(n))
                        copied.append(base)
        (BIN / "SOURCE.txt").write_text(
            f"rtl_433 {version}, file {program} from {url}\n"
            "rtl_433 is licensed GPL-2.0; source: https://github.com/merbanan/rtl_433\n",
            encoding="utf-8")
        print(f"Bundled {program} from {name} as bin/rtl_433.exe ({', '.join(copied)})")
        return 0
    print("No usable rtl_433 Windows build found for release", version)
    return 1


if __name__ == "__main__":
    sys.exit(main())
