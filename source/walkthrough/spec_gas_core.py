INTRO = """
The controller's rules: when to start, when to stop, how many tries, when to give up, and the exercise timer. It holds no pin numbers, radio or screen code, so the same file runs on the board, in the tests and in the simulator. `main.py` calls `Controller.tick()` about 100 times a second; everything below either feeds that method or is used by it.
"""

BLOCKS = [
('Header and version', 1, 4, """
Two comment lines describe the file and the Predator remote (START = the "2x" button pressed twice slowly, STOP = OFF once). `VERSION = "1.1.0"` is the number shown in the boot log, on the box's About screen and in backups.
"""),
('The settings table', 6, 48, """
- **`SETTINGS`** lists every adjustable setting, one line each, grouped as on the box and the web page: running automatically, start and stop checks, exercise runs, this box, sound, and the generator in use. Numbers have 7 fields: key, default, minimum, maximum, step, unit, label. Choices have 6: key, default, two unused fields, the list of choices, label.
- Highlights: `mode` is AUTO or MANUAL (1.1.0 dropped OFF). `run_conf_s` and `off_conf_s` are how long power must be on, or off, before it counts. `tries` is used for both starting and stopping. `ex_int_m` (Exer every) defaults to **540 min = 9 h** and is capped at 690 min (11 h 30), under the Predator receiver's 12 h sleep. `detect` is AC (the AC sense leads are connected) or BLIND (not connected). `beep_start` and `beep_alarm` replace 1.0.0's single buzzer setting.
- The last seven (`start_press` … `stop_wait_s`) belong to the generator in use: each generator keeps its own copy (block 5).
- **`TEXT_SETTINGS`** are the free-text ones edited only on the web page: home Wi-Fi name and password, the box's own Wi-Fi password, the web PIN and the box's name. `DEFAULT_PIN` "1234" and `DEFAULT_AP_PASS` "generator" are checked so the web page can warn while they are unchanged.
"""),
('Normalising the table', 51, 60, """
`_norm` turns both line shapes into the same 7 fields, so the rest of the code can read every setting the same way. For a choice setting, `lo`/`hi`/`step` are `None` and the choices sit where the unit would be. `SPEC` is the normalised list, and `SPEC_BY_KEY` finds one setting by its name.
"""),
('Exercise timer at boot', 63, 73, """
Works out "seconds since the generator last ran" when the board starts:
- after a soft or watchdog restart, the value saved in RTC memory (block 5 of `main.py`), never more than one full interval;
- after a real power-up nothing is known, so the first exercise is set `ex_boot_m` minutes after boot (default 10 min) by pretending the generator last ran one interval minus that long ago;
- with `ex_boot_m` at 0, a full interval is waited.
"""),
('Defaults, converting 1.0.0 settings, and checking settings', 76, 114, """
- **`default_config`** builds a full settings dictionary from the defaults in the table.
- **`migrate_config`** turns 1.0.0 setting names into 1.1.0 ones, keeping your values: `buzzer` becomes both beep settings, `start_tries` becomes `tries`, `press_ms` becomes the start and stop press lengths, and mode OFF becomes MANUAL. It works on a copy and only fills a new name that isn't already there.
- **`sanitize_config`** first converts, then starts from the defaults and copies in each value only if it is valid: text must be a string of 64 characters or fewer, a choice must be one of its choices, a number is converted to a whole number and clamped between its minimum and maximum. A missing or bad value gets its default, and keys the table doesn't know (such as 1.0.0's `oled`) are dropped. This is why a damaged or old `config.json`, or a 1.0.0 backup, can't put a wrong value into the controller.
"""),
('Generators: what each one holds, and the makes', 117, 161, """
- A generator is one machine plus its remote: its radio codes and the few settings that depend on the machine. Everything else belongs to the box. Up to `MAX_PROFILES` = 4.
- **`PROFILE_KEYS`** are those per-generator settings: start and stop presses, how long each press is held, the gap between presses, and how long it may take to start and to stop.
- **`MAKES`** gives each make its label, its short name (used for "Predator 1", "WEN 2" …), its pairing signal and its starting settings: **Predator 5000** (Start pressed twice, 30 s to start), **WEN DF452iX** (one press, 120 s to start, pairs with ON+OFF) and **Other generator** (one press, 60 s, no known pairing).
- **`_pname`** cleans a name: printable characters only, at most 20, or a fallback.
- **`_guess_make`** gives a 1.0.0 profile, which had no make, one: WEN if its name says so or it paired with ON+OFF, otherwise Predator.
- **`_clean_pcfg`** checks one generator's settings: converts 1.0.0 names, starts from the make's values, then runs them through `sanitize_config` so every value is in range.
"""),
('The Profiles class', 164, 254, """
The generators live in `self.d` = `{"active": index, "list": [{"name", "make", "rf", "cfg"}, …]}`, saved as `profiles.json`. The list may be empty: a new or factory-reset box has no generator.

- **`__init__`** checks the file and rebuilds it cleanly: bad entries are skipped, names cleaned, makes guessed for 1.0.0 profiles, settings checked, and a bad active index falls back to 0.
- **`cur` / `index` / `names` / `count`** answer simple questions. With no generators, `cur` is None and `index` is -1.
- **`store`** copies the generator settings from the live settings into the generator in use; **`apply`** copies them back into the live settings, checked. The controller only reads the live settings, so it doesn't need to know generators exist.
- **`select`** stores the current generator's settings, switches, and applies the new one.
- **`add`** appends a generator with its make's starting settings and no codes, and uses it if asked (the first one is always used). Refused past 4.
- **`auto_name`** finds the first free name such as "Predator 2".
- **`rename`** and **`delete`**: the generator in use can't be deleted ("use another generator first"); deleting one before it moves the active index down by one.
"""),
('Changing and showing a setting', 257, 280, """
- **`adjust`** is what one knob click does when editing a setting: a choice moves to the next or previous option (wrapping round); a number moves by its step and stays within its limits.
- **`fmt_setting`** turns a value into text: choices as they are, on/off settings as ON/OFF, the battery calibration as `1.000`, Exer every and Max run as hours and minutes (`9h00`), press lengths in seconds (`0.5s`), everything else as the number plus its unit.
"""),
('Chart history', 283, 315, """
Keeps the readings behind the web page's charts (AC Hz, battery volts and the inverter's request each have one).
- **`m`**: the last 60 one-second readings (the Minute view).
- **`h`** and **`d`**: 60 one-minute points (Hour) and 96 fifteen-minute points (Day). Each point is `[lowest, average, highest]` over its time, so a short dip still shows on the chart even though the average hides it. `acc` collects the readings for the point being built.
- **`__init__`** can take the saved day points back from `history.json`, so the Day chart survives a restart.
- **`add`** is called once a second. It returns True when a new day point was finished, which is when `main.py` saves the file (every 15 minutes, so the flash isn't worn by constant writing).
- **`get`** returns the readings for one view.
"""),
('Delayed: the steady-signal filter', 318, 334, """
A switch that only changes after the input has held its new value long enough. `on_s` is how long it must stay on to count as on, `off_s` how long off to count as off. A brief blip never gets through. The controller uses one for the inverter's request (Start delay / Stop delay) and one for "is the generator running" (On confirm and Off confirm).
"""),
('Presser: pressing the remote without stopping the program', 337, 371, """
Pressing START twice takes about 2.5 s, and the program can't stop for that. The presser keeps a list of steps (press for 0.5 s, release for 1.5 s, press, release) and `tick()` moves to the next step whenever the current one's time is up, then returns straight away.
- **`press`** adds the steps for a number of presses; the last release is 0.3 s.
- **`busy`** says whether presses are still going.
- **`abort`** clears the list and releases any button being held.
The `outputs` function it was given (`App.press` in `main.py`) does the actual radio sending.
"""),
('States', 374, 393, """
The nine states the controller can be in, numbered 0–8, with their names: IDLE, STARTING (pressing Start), CONFIRMING (waiting to see power), RETRY WAIT, RUNNING, STOPPING (pressing Stop), STOP CHECK (waiting for power to go), RUN (EXT) (running but started by someone else) and FAULT (the alarm). After the set number of failed starts, or stops, it goes to FAULT and never retries by itself. The screens and the web page show these in plainer words.

The History's wording lives here too: **`WHY_START`** says why a run started ("inverter asked for power", "exercise run", "you asked"), **`run_len`** writes a run's length as "42 min" or "1 h 05 min", and **`cap`** turns "START" into "Start" (MicroPython's text type has no `title()`, which once froze the add-generator screen on the board).
"""),
('Controller: starting values', 396, 422, """
- Keeps the settings, creates its presser, and takes the log function and stats from `main.py`.
- Makes sure every counter exists: good starts, failed starts, run seconds, exercises, unexpected stops, faults, last run length.
- Starts in IDLE with no attempts. `last_running` is set from the boot exercise value (block 4), which is how the exercise timer survives a restart.
- Two `Delayed` filters: one for the inverter's request, one for running.
- `pending` holds a command from the panel or the web page until the next tick; `alarm` drives the buzzer and FAULT light; `unexpected_times` remembers recent unexpected stops.
- **`ready`** is set by `main.py`: False when there is no generator, no codes to send, or a setup is running. Then nothing starts automatically and a Start command only logs "No generator set up".
"""),
('Commands and information', 424, 441, """
- **`cmd`** queues a command (start, stop, exercise, clear, ack, test presses) for the next tick.
- **`running` / `request`** give the filtered values.
- **`run_time`** is how long the current run has lasted (0 when not running).
- **`exercise_left`** is the seconds until the next exercise run, or `None` with exercise off.
"""),
('Internal helpers', 443, 484, """
- **`_set`** changes state, notes the time, and sets and logs the status message.
- **`_begin_start`** counts a try, queues the Start presses (count, hold length and gap from the generator's settings) and goes to STARTING. The first try logs why ("Starting (inverter asked for power)"); later ones log "Trying to start again (2 of 3)".
- **`_begin_stop`** does the same for Stop ("Stopping (inverter is done)", then "Still running, pressing Stop again (2 of 3)"), with the same number of tries.
- **`_fault`** records the reason and kind (start, stop or unexpected), turns the alarm on, counts the fault and goes to FAULT.
- **`_ended_run`** adds the run's length to the total and to "last run", then clears the run start time.
"""),
('tick(): reading the inputs', 485, 500, """
Every tick starts the same way: store the raw inputs (for the screens), advance the presser, and with the AC sense leads not connected (BLIND) use the controller's own guess instead of AC sense. Then the two filters give the steady request and running values: running needs power for `run_conf_s` to count, and stopped needs it gone for `off_conf_s`. While running, `last_running` is kept at now, which resets the exercise countdown. It also takes any queued command and works out how long the current state has lasted (`el`).
"""),
('tick(): commands that work in any state', 502, 517, """
- **clear** turns the alarm off and, in FAULT, resets the tries and goes back to IDLE.
- **ack** only silences the alarm (BACK on the Status screen).
- **test_start / test_stop / test_aux** send one press of that button (if the presser is free), held as long as the generator's setting says, for "Send Start" and "Send Stop".
"""),
('tick(): what is wanted right now', 519, 522, """
The comment spells out MANUAL: only your Start and Stop.
- `want_demand`: mode is AUTO and the inverter's request has been steady long enough.
- `ex_due`: mode is AUTO, exercise is on, and the generator hasn't run for a full interval. In MANUAL there are no exercise runs (Exercise now still works, as a command).
"""),
('tick(): IDLE', 524, 541, """
If the generator is already running, someone started it by hand: go to RUN (EXT). If the box isn't `ready` (no generator), a Start or Exercise command only logs "No generator set up". Otherwise reset the try counters and start for the first reason that applies, in this order: a Start command, an Exercise command, the inverter's request, an exercise that is due.
"""),
('tick(): pressing Start and waiting for it to run', 543, 565, """
- **STARTING:** a Stop command cancels. When the presses finish, go to CONFIRMING (with no AC sense leads, assume it started).
- **CONFIRMING:** power confirmed → count a good start (and an exercise if that was the reason) and go to RUNNING. A Stop command presses Stop. After the generator's start wait with no power, count a failed start and either wait to retry or, on the last try, FAULT with "Alarm: didn't start after 3 tries".
"""),
('tick(): waiting to retry', 567, 576, """
Retrying only continues while it still makes sense: a demand start needs the request still on; manual and exercise starts keep going. If the generator turns up running, it was a late start → RUNNING. A stop command, or the reason going away, abandons the start. When the retry wait is over, try again.
"""),
('tick(): RUNNING', 578, 604, """
- **It stopped by itself:** record the run and an unexpected stop. Three in an hour → FAULT. If the inverter still wants power, restart straight away with fresh tries; otherwise go to IDLE.
- An exercise run that the inverter starts asking for becomes a demand run, so it isn't stopped after 5 minutes.
- **Stop when:** a Stop command; the max run time is reached (if set, in any mode); in AUTO, a demand run whose request has ended, once the minimum run time has passed ("inverter done"); in AUTO, an exercise run that has done its run time. In MANUAL only the first two apply, so a run keeps going until you stop it.
"""),
('tick(): pressing Stop and checking it stopped', 606, 620, """
- **STOPPING:** when the presses finish go to STOP CHECK (with no AC sense leads, assume it stopped).
- **STOP CHECK:** power gone → record the run and go to IDLE with "Stopped after 42 min". Still running after the generator's stop wait → press Stop again, up to `tries` times, then FAULT with "Alarm: didn't stop after 3 tries".
"""),
('tick(): running but started outside', 622, 630, """
The controller doesn't stop a generator someone else started unless told to. When it stops, record the run and go to IDLE. A stop command presses STOP. If the inverter starts asking for power, take it over as a demand run so the controller stops it when the request ends.
"""),
('tick(): FAULT', 632, 639, """
FAULT ends by itself only when the problem has visibly gone away: after a start or unexpected-stop fault, the generator running (someone started it) → alarm off, RUN (EXT); after a stop fault, the generator stopping → record the run, IDLE. Otherwise it stays in FAULT until Clear fault.
"""),
]
