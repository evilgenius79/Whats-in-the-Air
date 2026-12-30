# What's In The Air

Plug in a cheap RTL-SDR USB dongle and see, in plain English, what is
transmitting around you. No radio knowledge needed, nothing to tune, no modes
to pick.

![The dashboard](docs/screenshot.png)

Your neighbourhood is full of small radio transmitters: weather stations,
fridge and pool thermometers, the tire pressure sensors in passing cars,
doorbells, utility meters. This app listens for them and tells you what it
heard, like this:

> Found a weather station: 46°F, 92% humidity, wind 4 mph from the west-northwest.
>
> A car tire sensor checked in: 34 psi, 84°F.
>
> Found a water meter: reading 404,986.

It only listens. It never transmits.

## Try it without a dongle

The demo replays real recorded signals, so you can see the page before buying
anything.

**Windows:** download `WhatsInTheAir-windows.zip` from the
[Releases page](https://github.com/evilgenius79/Whats-in-the-Air/releases),
unzip it, open a Command Prompt in the folder and run:

```
WhatsInTheAir.exe --demo
```

**Linux, Raspberry Pi, Mac:** with Python 3.10 or newer,

```
git clone https://github.com/evilgenius79/Whats-in-the-Air
cd Whats-in-the-Air
python3 run.py --demo
```

There is nothing to `pip install`. The app uses only Python's standard library.

## Use it for real

You need an RTL-SDR dongle (about $30; any RTL2832U-based one, including the
RTL-SDR Blog V3 and V4) and the antenna it came with.

### Windows

1. **One-time driver setup.** Plug in the dongle, run
   [Zadig](https://zadig.akeo.ie) as administrator, tick *Options, List All
   Devices*, choose **Bulk-In, Interface (Interface 0)** (it may show as
   RTL2832U or Blog V4; make sure it is Interface 0, not 1), check the target
   driver is **WinUSB**, and click *Replace Driver*.
2. Double-click `WhatsInTheAir.exe`. Your browser opens the page.
3. Wait a few minutes. The dongle takes turns between bands, and most sensors
   only speak about once a minute.

The Windows download already contains the rtl_433 decoder.

### Linux and Raspberry Pi

```
sudo apt install rtl-433
python3 run.py
```

The `rtl-433` package brings in the RTL-SDR library and its USB permission
rules. If the page says the dongle could not be opened, unplug it and plug it
back in. If it still will not open, the kernel's TV-tuner driver has probably
claimed the dongle; tell it not to, then replug:

```
echo 'blacklist dvb_usb_rtl28xxu' | sudo tee /etc/modprobe.d/blacklist-rtl.conf
```

Tested with rtl_433 22.11 (Debian 12, Raspberry Pi OS), 23.11 (Ubuntu 24.04),
25.12 and current development builds.

### See it on your phone

By default the page is only reachable from the computer running the app. To
open it from a phone on the same Wi-Fi:

```
WhatsInTheAir.exe --host 0.0.0.0        (or: python3 run.py --host 0.0.0.0)
```

and browse to the second address it prints.

## What it listens to

One dongle can only hear a slice of the radio spectrum at a time, so the app
takes turns:

| Band | Stays for | What talks there (US plan) |
|---|---|---|
| 433 MHz | 60 s | weather stations, thermometers, home sensors |
| 315 MHz | 45 s | car tire sensors, some remotes |
| 915 MHz | 45 s | newer weather stations and sensors, some utility meters |

Outside North America use `--region eu` (433 and 868 MHz).

## Options

```
--demo            replay real recorded signals, no dongle needed
--region us|eu    which bands to listen on (default us)
--host ADDRESS    0.0.0.0 to allow phones and other computers on your network
--port NUMBER     default 8765
--no-browser      do not open the browser at startup
--rtl433 PATH     use a specific rtl_433 program
--device INDEX    which dongle, if several are plugged in
--check           report whether the rtl_433 decoder was found
```

## How it works

```
RTL-SDR dongle -> rtl_433 (decodes signals to JSON) -> describe.py (plain English)
                                                    -> tracker.py  (what is news?)
                                                    -> server.py   (local web page)
```

All of the signal decoding is done by the excellent
[rtl_433](https://github.com/merbanan/rtl_433) project, which understands
hundreds of devices. This app adds the parts a newcomer needs: it runs rtl_433
for you, hops between bands, groups repeats into devices, decides what is
worth mentioning, and words it for people.

Sensors repeat themselves constantly, so the feed only gets a line when a
device is heard for the first time, comes back after 15 quiet minutes, its
reading moves noticeably (at most once every 10 minutes per device), or
something happens (a button press, a doorbell, a door opening).

## What it does not do yet

Stated plainly, so nobody is surprised:

- **Tested without a radio so far.** Everything is exercised against real
  rtl_433 output from its public sample recordings, against rtl_433 22.11,
  23.11, 25.12 and current development builds, and against the real "no
  dongle" path. A full run with a dongle on real air still needs doing, and the band
  dwell times are first guesses.
- **Utility meters are hit and miss.** Water and power meters hop across
  902-928 MHz. A single dongle parked at 915 MHz hears only some bursts.
- **Car remotes mostly need a newer rtl_433.** The key-fob decoders shown in
  the demo are in rtl_433's development version, not the 25.12 release that
  the Windows download bundles.
- **No aircraft, pagers or voice.** Those need different decoders and are the
  next things to add.
- **Nothing is saved.** Closing the app forgets what it heard.
- **One dongle.** Several dongles, each parked on its own band, would hear
  much more.

## Good manners

Everything shown is broadcast in the clear by the devices themselves, and the
app only receives. Even so, what your neighbours' gadgets say is their
business: enjoy seeing what is out there, and think before sharing readings
that identify someone else's home or car. Rules on receiving and sharing radio
traffic differ between countries.

## Development

```
python -m unittest discover -s tests -v     # run the tests
python tools/build_exe.py                   # package one self-contained program
python tools/fetch_rtl433_windows.py        # Windows: bundle the decoder first
```

The demo and test data are real rtl_433 decodes of recordings from
[rtl_433_tests](https://github.com/merbanan/rtl_433_tests); regenerate them
with `tools/make_samples.py`. Third-party components are listed in
[THIRD_PARTY.md](THIRD_PARTY.md).
