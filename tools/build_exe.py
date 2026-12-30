"""Package the app as one self-contained program with PyInstaller.

Usage:
    pip install pyinstaller
    python tools/fetch_rtl433_windows.py     # Windows only: bundles the decoder
    python tools/build_exe.py

The result is dist/WhatsInTheAir(.exe). Anything in ./bin is bundled, so on
Windows the download contains rtl_433 and a new user has a single file to run.
It stays a console program on purpose: the window shows the address to open
and closing it stops the app.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent


def data(src: str, dest: str) -> str:
    return f"{ROOT / src}{os.pathsep}{dest}"


def main() -> int:
    args = [
        str(ROOT / "run.py"),
        "--name", "WhatsInTheAir",
        "--onefile",
        "--console",
        "--noconfirm",
        "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        "--add-data", data("whatsintheair/web", "whatsintheair/web"),
        "--add-data", data("whatsintheair/demo.jsonl", "whatsintheair"),
    ]
    bundled = sorted((ROOT / "bin").glob("*")) if (ROOT / "bin").is_dir() else []
    for f in bundled:
        if f.suffix.lower() == ".txt":
            args += ["--add-data", f"{f}{os.pathsep}bin"]
        else:
            args += ["--add-binary", f"{f}{os.pathsep}bin"]
    print("Bundling decoder files:", [f.name for f in bundled] or "none (rtl_433 must be installed)")
    PyInstaller.__main__.run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
