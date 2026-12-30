What's In The Air
=================

Plug in an RTL-SDR USB dongle and see, in plain English, what is transmitting
around you: weather stations, thermometers, car tire sensors and more.


Try it right now, no dongle needed
----------------------------------
Open a Command Prompt in this folder and run:

    WhatsInTheAir.exe --demo

It replays real recorded signals so you can see what the page looks like.


Using it with a dongle
----------------------
1. One-time driver setup. Windows does not let programs talk to the dongle
   until it has the WinUSB driver:
     a. Plug in the dongle.
     b. Download Zadig from https://zadig.akeo.ie and run it as administrator.
     c. Options menu, tick "List All Devices".
     d. Pick "Bulk-In, Interface (Interface 0)" in the drop-down. It may show
        as RTL2832U or "Blog V4" instead. Make sure it is Interface 0, not 1.
        Do not pick your mouse, keyboard or anything else.
     e. Make sure the box right of the green arrow says WinUSB, then click
        Replace Driver (or Install Driver).

2. Double-click WhatsInTheAir.exe. A window opens, then your browser.
   Leave the window open; closing it stops the app.

3. Give it a few minutes. The dongle takes turns between three radio bands
   and most sensors only speak about once a minute.

If Windows SmartScreen says it does not recognise the app, choose
"More info" then "Run anyway". The program is not code-signed yet.


See it on your phone
--------------------
Run it like this and open the second address it prints, on the same Wi-Fi:

    WhatsInTheAir.exe --host 0.0.0.0

Windows may ask whether to allow it through the firewall; say yes for
private networks.


More
----
Project page and source: https://github.com/evilgenius79/Whats-in-the-Air
This download includes the rtl_433 decoder; see THIRD_PARTY.md.
