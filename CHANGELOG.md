# Changelog

Every change is listed here. Versions: firmware MAJOR.MINOR.PATCH, PCB and enclosure Rev A, B, ... (see the README).

## Unreleased

Nothing yet.

## 1.1.0 – 2026-12-15

Firmware 1.1.0: a simpler web page and front panel. PCB Rev A and Enclosure Rev A are unchanged. Your settings, generators and remote codes are kept when you copy the new files onto a 1.0.0 box.

**Web page (new, one file: `firmware/www.gz`)**
- Four pages: Home, Generators, Settings and History. Settings are written as plain sentences, grouped and clearly separated.
- Home shows what the generator is doing in words, Start and Stop, *When should it run?* (Automatically or Manually), the next exercise run with *Run now*, and live charts of generator power (AC Hz), battery voltage and the inverter's request, each viewable over the last minute, hour or day.
- Adding a generator is a guided setup: pick Predator 5000, WEN DF452iX or another generator, press its remote buttons near the box to copy them, then test Start and Stop before saving. Copying the remote is the main way, because the Predator keeps only one paired remote. *New remote ID* (the box becomes its own remote and you pair it) is still there behind a warning.
- For other generators the setup asks how the remote starts and stops it: one press, two presses, or press and hold.
- Each generator has its own timing (number of presses, how long each press is held, the gap between presses, and how long it takes to start and to stop).
- PIN, box Wi-Fi password and home Wi-Fi password are typed twice, with *Show what I typed*, so you set what you meant to.
- On the box's own Wi-Fi no PIN is needed once its password has been changed from the default. Home warns while the PIN or the box Wi-Fi password is still the default.
- Backup and restore in one place, with a note on exactly what they hold; restore also accepts a 1.0.0 backup. Reset choices: clear history, reset settings (generators kept), factory default (everything erased), each confirmed by typing RESET.
- The page is served from flash with the font and icons built in, so it works with no internet; the browser keeps a copy until the firmware changes.

**How it runs**
- Two modes: *Automatically* (follows the inverter, exercise runs on) and *Manually* (only your Start and Stop; no automatic starts and no exercise runs; a run you started keeps going until you stop it). 1.0.0's OFF mode becomes Manually.
- Stops are retried like starts: the *tries* setting covers both (the rest between tries applies to starts).
- Separate on and off confirm times: how long power must be seen before it counts as running, and how long it must be gone before it counts as stopped.
- *How it knows it is running* is one box-wide setting: AC sense, or *Not connected* for installs without the AC sense leads (the box then trusts that a start worked).
- The buzzer setting is split in two: a beep before a start, and the alarm.
- The day's chart history is saved every 15 minutes and survives a restart.
- History is written in plain words, the same on the box and the web page: "Starting (inverter asked for power)", "Didn't start, trying again in 20s", "Alarm: didn't start after 3 tries", "Stopped after 42 min", "Remote start: heard twice, ok", "Box: Stop pressed". Technical lines (radio code details, the memory check) go only to `log.txt`.
- New factory defaults: 10 s start and stop delays, 5 min minimum run, no maximum, 10 s on and off confirm, 3 tries, 20 s between tries, exercise every 9 h for 5 min and 10 min after power-up, PIN 1234, box Wi-Fi password `generator`. Factory default now leaves the box with no generators.

**Front panel**
- Turn the knob on the home screen for Status (state in large letters, generator, AC, battery, inverter and what happens next), History and About.
- Press for the menu: Start or Stop (always asks first, with No selected), Clear alarm, Exercise now, Mode, Generators, Settings, History, Reset and About.
- Generators: use, send Start or Stop, teach the remote again, new remote ID, timing, delete (with a dialled code), and add a generator by teaching its remote first.
- BACK on the Status screen silences the alarm.

**Fixes found on the board**
- Adding a generator on the box froze after picking the make (the knob stopped working, BACK still worked): the teach screen used a text function MicroPython doesn't have. `test_webpoll.py` now checks the firmware for such functions.
- The knob and screen could stall for up to 2 s at a time while the web page was open: the web server waited on spare connections browsers open in advance. It now never waits for a connection that hasn't sent anything (also in 1.0.0).
- Holding the knob to go back now takes 1 s, as the manual says (was 0.8 s), so a firm press isn't taken as Back.

**Removed**
- The 0.96" SSD1306 screen option: the 1.3" SH1106 is the only screen.

**Tests and tools**
- New `test_api.py` (logins, passwords, adding and switching generators, backup and restore including a 1.0.0 backup, delete and resets), `test_panel.py` (front panel menus) and `test_page.py` (the web page in a browser), run against the new desktop test bench `devserver.py`, which simulates a Predator, its fob, the inverter and the AC sense. They replace `test_webradio`, `test_protect`, `test_backup`, `test_profiles` and `test_factory`.
- `docs/simulator.html` is now the 1.1.0 simulator (web page and box side by side), with a 48 V battery and a knob that works like the real encoder: drag to turn it one click at a time, click to press, hold 1 s for Back. The PCB view with its lessons moves to `docs/board_explorer.html`.
- `source/web/` holds the web page source and `build.py`, which builds `firmware/www.gz`.

### Source scripts

- Source scripts: `bom.py` and `schematic.py` now create their `source/docs/` output folder themselves; the empty placeholder file and a stray generated copy of `wiring_lid.png` are removed, and both are now ignored by git. No change to the board, enclosure or firmware.

## 1.0.0 – 2026-12-09

First public release: **PCB Rev A**, **Enclosure Rev A**, **Firmware 1.0.0**.

- Starts and stops a Predator 5000 inverter generator by 433.92 MHz radio when the SunGold SP6548 inverter's dry contact asks; confirms running by isolated AC sense.
- Learns (clones) a fixed-code EV1527 fob, makes its own remote ID to pair, or makes Predator codes without a fob.
- Up to 4 generator profiles with Predator and WEN templates.
- Start retries, fault alarm, exercise runs every 10 h, minimum and maximum run times.
- Front panel (OLED, knob, BACK, 3 LEDs, buzzer) and phone web page with backup, restore and log download.
- Settings and factory reset protected by a dialled code (panel) or a typed word (web).
