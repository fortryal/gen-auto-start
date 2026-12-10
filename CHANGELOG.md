# Changelog

Every change is listed here. Versions: firmware MAJOR.MINOR.PATCH, PCB and enclosure Rev A, B, ... (see the README).

## Unreleased

- Source scripts: `bom.py` and `schematic.py` now create their `source/docs/` output folder themselves; the empty placeholder file and a stray generated copy of `wiring_lid.png` are removed, and both are now ignored by git. No change to the board, enclosure or firmware.

## 1.0.0 – 2026-12-09

First public release: **PCB Rev A**, **Enclosure Rev A**, **Firmware 1.0.0**.

- Starts and stops a Predator 5000 inverter generator by 433.92 MHz radio when the SunGold SP6548 inverter's dry contact asks; confirms running by isolated AC sense.
- Learns (clones) a fixed-code EV1527 fob, makes its own remote ID to pair, or makes Predator codes without a fob.
- Up to 4 generator profiles with Predator and WEN templates.
- Start retries, fault alarm, exercise runs every 10 h, minimum and maximum run times.
- Front panel (OLED, knob, BACK, 3 LEDs, buzzer) and phone web page with backup, restore and log download.
- Settings and factory reset protected by a dialled code (panel) or a typed word (web).
