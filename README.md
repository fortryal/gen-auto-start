# Gen Auto-Start Controller

**PCB Rev A · Enclosure Rev A · Firmware 1.1.0**

A small controller that starts and stops a remote-start inverter generator by radio, whenever an off-grid inverter's dry contact asks for it. It confirms the generator is really running by sensing its AC output, retries a failed start, runs the generator on a schedule so the engine and its remote receiver stay ready, and can be watched and controlled from a phone over Wi-Fi.

Built and tested with a **Predator 5000** inverter generator (Harbor Freight 70143 / 71367) and a **SunGold SP6548** inverter. A WEN DF452iX profile is included but not yet tested on a real generator.

![Board top view](docs/images/pcb_revA_top.png)

![Finished controller](docs/images/controller_closed.png)

## What it does

- **Starts by radio:** learns (clones) the 433.92 MHz code of your generator's key fob, or becomes its own remote that you pair once. No wires to the generator.
- **Follows the inverter:** the SP6548 dry contact closes on low battery; the controller starts the generator, runs it at least the minimum time, and stops it when the inverter is done.
- **Checks it worked:** isolated AC sense confirms the generator is running. Up to 3 tries to start (and to stop), then an alarm.
- **Exercises the generator** every 9 h (the Predator's remote receiver shuts down after 12 h without a start).
- **Automatically or Manually:** follow the inverter, or only start and stop when you say so.
- **Up to 4 generators**, each with its own remote codes and timing, added by a guided setup (Predator 5000, WEN DF452iX or another generator).
- **Front panel:** 1.3" OLED, knob, BACK button, PWR / RUN / FAULT lights and a buzzer.
- **Phone web page:** status in plain words, start/stop, live charts (last minute, hour or day), settings, guided generator setup, history, backup and restore. Works with no internet.

## Hardware

| Item | Details |
| --- | --- |
| Board | 86.4 × 64.2 mm, 2 layers, all 75 parts fitted by JLCPCB (no board soldering) |
| Processor | ESP32-S3-WROOM-1-N16R8, MicroPython firmware, programmed over the board's USB-C |
| Radio | Ebyte E07-400M10S (CC1101) 433.92 MHz module with an SMA antenna |
| Power | 12–60 V DC from the battery bank, about 1 W; USB-C for programming |
| Inputs | Inverter dry contact (isolated), 120/240 V AC generator sense (isolated) |
| Enclosure | 3D-printed tray, lid, gland plate and USB door; about 94 × 94 × 32 mm |

## Repository layout

| Folder | Contents |
| --- | --- |
| [`docs/`](docs) | **[Build guide](docs/GenAutoStart_build_guide.pdf)**, **[user manual](docs/GenAutoStart_user_manual.pdf)**, **[firmware walkthrough](docs/GenAutoStart_firmware_walkthrough.pdf)** (every line of code explained), the **[simulator](docs/simulator.html)** and **[board explorer](docs/board_explorer.html)** (download and open in a browser) and the pictures |
| [`firmware/`](firmware) | The files to copy onto the board: seven MicroPython files and the web page `www.gz` |
| [`hardware/pcb/`](hardware/pcb) | Gerbers (and `GenAutoStart_RevA_gerbers.zip`), JLCPCB BOM and CPL files, full BOM, schematic |
| [`hardware/enclosure/`](hardware/enclosure) | STL files and a Bambu Studio print plate |
| [`source/`](source) | *Optional, not needed to build or use the controller.* The scripts that generate the board, enclosure, diagrams, web page (`web/build.py`), simulator, board explorer, manuals (`manual/build_manual.py`) and walkthrough (`walkthrough/make_pdf.py`), plus the firmware tests |

## Getting started

1. **Order the board** from JLCPCB with PCB assembly, using the files in `hardware/pcb/` (build guide: *Ordering the board from JLCPCB*).
2. **Print the enclosure** from `hardware/enclosure/` and buy the lid parts listed in the build guide.
3. **Assemble and power-test** the board, then fit the lid parts and wire the three cables (battery, AC sense, dry contact).
4. **Install MicroPython** (the ESP32-S3 **Octal-SPIRAM** build) and copy everything in `firmware/` (seven `.py` files and `www.gz`) to the board with Thonny.
5. **Add your generator** (the web page's guided setup copies your remote), set up the inverter, and run the commissioning tests in the build guide before leaving it unattended.

Try the [simulator](docs/simulator.html) first: the web page and the box's screen and knob side by side, with a simulated generator and inverter. The [board explorer](docs/board_explorer.html) shows the real board's tracks with lessons on how each circuit works.

## Running the firmware tests (optional)

Not needed to build or use the controller: everything for that is in `hardware/`, `firmware/` and `docs/`. The tests are only for changing the firmware. They run the real firmware on a desktop Python with mocked hardware:

```
cd source/tests
python3 test_core.py      # also test_rf, test_button, test_api, test_panel, test_webpoll
python3 test_page.py      # the web page in a real browser (needs Playwright)
python3 devserver.py      # the test bench: open http://localhost:8800 to use the real page on a simulated generator
```

They need Python 3, Pillow and numpy; `test_page.py` also needs Playwright with Chromium.

## Safety

The controller starts a generator automatically, at any time, without warning, and the box has 120 V from the generator line inside it. Read the *Safety* section of the build guide before building. Dry indoor locations only. Fuse the battery and AC-sense leads as the guide says. Use it only with your own equipment.

## Versions and changes

| Part | Version |
| --- | --- |
| PCB | Rev A (silkscreen "GEN AUTO-START REV A") |
| Enclosure | Rev A |
| Firmware | 1.1.0 (shown in History when the box starts, and on the box's About screen) |

How the numbers move:

- **Firmware** uses MAJOR.MINOR.PATCH. A bug fix raises the last number (1.0.1), a new feature that keeps your saved settings raises the middle one (1.1.0), and a change that means setting the controller up again raises the first (2.0.0).
- **PCB and enclosure** go to the next letter (Rev B) only when something you order or print changes. The silkscreen and file names change with it.
- **Docs** name the set they cover on their first line and are updated with every change.
- Every change is listed in [CHANGELOG.md](CHANGELOG.md) under *Unreleased*; a release gives those entries a version number and a tagged download on the [Releases](../../releases) page. Older versions stay in the repository history.

## License

**Personal, non-commercial use only.** This work is licensed under [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/): you may build it for yourself, but you may not sell it, sell controllers or kits made from it, or share changed versions. See [LICENSE](LICENSE).

Predator, WEN and SunGold Power are trademarks of their respective owners. This project is not affiliated with or endorsed by any of them.

## Credits

Designed and built by Ryan Fortelney, with the circuit board, firmware, enclosure and documentation developed together with Claude, an AI assistant made by Anthropic.
