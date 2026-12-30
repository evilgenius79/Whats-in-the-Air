# Third-party software

What's In The Air does not decode radio signals itself. It runs the open-source
**rtl_433** program and puts its output into plain words.

## Bundled in the Windows download

| Component | What it does | License | Source |
|---|---|---|---|
| rtl_433 25.12 (`rtl_433_64bit_static.exe` from the official `rtl_433-win-x64-25.12.zip`) | Receives and decodes the signals | GPL-2.0 | https://github.com/merbanan/rtl_433 |
| librtlsdr 2.0.2 (linked into that program) | Talks to the RTL-SDR dongle | GPL-2.0-or-later | https://github.com/osmocom/rtl-sdr |
| libusb 1.0.29 (linked into that program) | USB access | LGPL-2.1-or-later | https://github.com/libusb/libusb |
| Python runtime (packed by PyInstaller) | Runs the app | PSF License | https://www.python.org |

The rtl_433 program is included unmodified, exactly as published by the
rtl_433 project, and runs as a separate program. Its complete source code for
this version is at https://github.com/merbanan/rtl_433/tree/25.12. The library
versions above are the ones named in rtl_433's release build script
(`.ci/scripts/do_sysroot.sh` at tag 25.12).

## Used for testing and the demo

The demo data (`whatsintheair/demo.jsonl`) and test samples
(`tests/samples/decodes.jsonl`) are rtl_433 decodes of recordings from
https://github.com/merbanan/rtl_433_tests, regenerated with
`tools/make_samples.py`.
