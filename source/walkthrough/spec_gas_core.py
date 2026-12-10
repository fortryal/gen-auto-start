INTRO = """
The controller's rules: when to start, when to stop, how many tries, when to give up, and the exercise timer. It holds no pin numbers, radio or screen code, so the same file runs on the board, in the tests and in the simulator. `main.py` calls `Controller.tick()` about 100 times a second; everything below either feeds that method or is used by it.
"""

BLOCKS = [
("Header and version", 1, 4, """
Two comment lines describe the file and the Predator remote (START = the "2x" button pressed twice slowly, STOP = OFF once). `VERSION = "1.0.0"` is the number shown in the boot log, on the web page and in backups.
"""),
("The settings table", 6, 41, """
- **`SETTINGS`** lists every adjustable setting, one line each. Numbers have 7 fields: key, default, minimum, maximum, step, unit, label. Choices have 6: key, default, two unused fields, the list of choices, label. The OLED settings menu and the web Settings page are both built from this list, so adding a line here adds the setting everywhere.
- Highlights: `ex_int_m` (Exer every) defaults to **600 min = 10 h** and is capped at 690 min (11 h 30), under the Predator receiver's 12 h sleep; `start_press` 2 / `stop_press` 1 match the Predator remote; `press_ms` 500 and `gap_ms` 1500 are the press and pause lengths.
- **`TEXT_SETTINGS`** are the free-text ones edited only on the web page: home Wi-Fi name and password, the hotspot password, the web PIN and the controller's name. `DEFAULT_PIN` "1234" keeps the web buttons locked until you change it.
"""),
("Normalising the table", 44, 53, """
`_norm` turns both line shapes into the same 7 fields, so the rest of the code can read every setting the same way. For a choice setting, `lo`/`hi`/`step` are `None` and the choices sit where the unit would be. `SPEC` is the normalised list, and `SPEC_BY_KEY` finds one setting by its name.
"""),
("Exercise timer at boot", 56, 66, """
Works out "seconds since the generator last ran" when the board starts:
- after a soft or watchdog restart, the value saved in RTC memory (block 5 of `main.py`), never more than one full interval;
- after a real power-up nothing is known, so the first exercise is set `ex_boot_m` minutes after boot (default 10 min) by pretending the generator last ran one interval minus that long ago;
- with `ex_boot_m` at 0, a full interval is waited.
"""),
("Defaults and checking settings", 69, 90, """
- **`default_config`** builds a full settings dictionary from the defaults in the table.
- **`sanitize_config`** starts from the defaults and copies in each value from the file only if it is valid: text must be a string of 64 characters or fewer, a choice must be one of its choices, a number is converted to a whole number and clamped between its minimum and maximum. A missing or bad value gets its default. This is why a damaged or old `config.json` can't put a wrong value into the controller.
"""),
("Generator profiles: what a profile holds", 93, 111, """
- A profile is one generator with its remote: its radio codes plus the settings that depend on the generator. Up to `MAX_PROFILES` = 4.
- **`PROFILE_KEYS`** are the settings stored per profile: press counts and timing, pair signal, start and stop waits, run confirm, start tries, retry wait, run detect and the three exercise settings. Everything else (mode, Start if, delays, min/max run, Wi-Fi, display, buzzer) is shared.
- **`TEMPLATES`** are the starting points offered when adding a profile: copy the current one, **Predator** (2 START presses, START as pair signal, 10 h exercise, 45 s start wait) or **WEN** (1 press, ON+OFF pair signal, 120 s start wait).
- **`_pname`** cleans a profile name: printable characters only, at most 16, or a fallback such as "Generator 2".
"""),
("The Profiles class", 114, 199, """
The profiles live in `self.d` = `{"active": index, "list": [{"name", "rf", "cfg"}, …]}`, saved as `profiles.json`.

- **`__init__`** checks the file and rebuilds it cleanly. On the first boot there is no profile file, so the controller starts with one profile, "Generator 1", with no codes and the current settings. Bad entries are skipped, names cleaned, and a bad active index falls back to 0.
- **`cur` / `index` / `names` / `count`** answer simple questions: the active profile, its number, all names, how many.
- **`store`** copies the generator settings from the live settings into the active profile; **`apply`** copies the active profile's settings back into the live settings, checked by `sanitize_config`. The controller only ever reads the live settings, so it doesn't need to know profiles exist.
- **`select`** stores the current profile's settings, switches, and applies the new one.
- **`add`** refuses past 4 profiles, starts the new profile from the current settings with the chosen template on top, adds it with empty codes and makes it active.
- **`rename`** cleans and sets the name. **`delete`** refuses to delete the only profile or the active one, then removes it and fixes the active index if it shifted.
"""),
("Changing and showing a setting", 202, 223, """
- **`adjust`** is what one knob click does in the settings menu: a choice moves to the next or previous option (wrapping round); a number moves by its step and stays within its limits.
- **`fmt_setting`** turns a value into display text: choices as they are, on/off settings as ON/OFF, the battery calibration as `1.000`, Exer every and Max run as hours and minutes (`10h00`), everything else as the number plus its unit.
"""),
("Delayed: the steady-signal filter", 226, 242, """
A switch that only changes after the input has held its new value long enough. `on_s` is how long it must stay on to count as on, `off_s` how long off to count as off. A brief blip never gets through. The controller uses one for the inverter's request (Start delay / Stop delay) and one for "is the generator running" (Run confirm on, 10 s off).
"""),
("Presser: pressing the remote without stopping the program", 245, 279, """
Pressing START twice takes about 2.5 s, and the program can't stop for that. The presser keeps a list of steps (press for 0.5 s, release for 1.5 s, press, release) and `tick()` moves to the next step whenever the current one's time is up, then returns straight away.
- **`press`** adds the steps for a number of presses; the last release is 0.3 s.
- **`busy`** says whether presses are still going.
- **`abort`** clears the list and releases any button being held.
The `outputs` function it was given (`App.press` in `main.py`) does the actual radio sending.
"""),
("States", 282, 286, """
The nine states the controller can be in, numbered 0–8, and the names shown on the OLED and web page: IDLE, STARTING (pressing START), CONFIRMING (waiting to see AC), RETRY WAIT, RUNNING, STOPPING (pressing STOP), STOP CHECK (waiting for AC to go), RUN (EXT) (running but started by someone else) and FAULT. After the set number of failed starts it goes to FAULT and never retries by itself.
"""),
("Controller: starting values", 289, 314, """
- Keeps the settings, creates its presser, and takes the log function and stats from `main.py`.
- Makes sure every counter exists: good starts, failed starts, run seconds, exercises, unexpected stops, faults, last run length.
- Starts in IDLE with no attempts. `last_running` is set from the boot exercise value (block 4), which is how the exercise timer survives a restart.
- Two `Delayed` filters: one for the request, one for running.
- `pending` holds a command from a menu or the web page until the next tick; `alarm` drives the buzzer and FLT LED; `unexpected_times` remembers recent unexpected stops.
"""),
("Commands and information", 316, 333, """
- **`cmd`** queues a command (start, stop, exercise, clear, ack, test presses) for the next tick.
- **`running` / `request`** give the filtered values.
- **`run_time`** is how long the current run has lasted (0 when not running).
- **`exercise_left`** is the seconds until the next exercise run, or `None` with exercise off.
"""),
("Internal helpers", 335, 367, """
- **`_set`** changes state, notes the time, and sets and logs the status message.
- **`_begin_start`** counts a try, queues the START presses and goes to STARTING, logging "Start try 1/3 (demand)".
- **`_begin_stop`** does the same for STOP ("Stop try 1/3 (…)").
- **`_fault`** records the reason and kind (start, stop or unexpected), turns the alarm on, counts the fault and goes to FAULT.
- **`_ended_run`** adds the run's length to the total and to "last run", then clears the run start time.
"""),
("tick(): reading the inputs", 369, 384, """
Every tick starts the same way: store the raw inputs (for the screens), advance the presser, and in BLIND mode use the controller's own guess instead of AC sense. Then the two filters give the steady request and running values; while running, `last_running` is kept at now, which resets the exercise countdown. It also takes any queued command and works out how long the current state has lasted (`el`).
"""),
("tick(): commands that work in any state", 386, 401, """
- **clear** turns the alarm off and, in FAULT, resets the tries and goes back to IDLE.
- **ack** only silences the alarm.
- **test_start / test_stop / test_aux** send one press of that button (if the presser is free), for testing from the menu or web page.
"""),
("tick(): mode OFF", 403, 410, """
Switching to OFF in the middle of anything stops pressing. If the generator is running it goes to RUN (EXT): the controller watches but won't touch it. Otherwise it goes to IDLE.
"""),
("tick(): what is wanted right now", 412, 413, """
- `want_demand`: mode is AUTO and the inverter's request has been steady long enough.
- `ex_due`: mode is AUTO or MANUAL, exercise is on, and the generator hasn't run for a full interval.
"""),
("tick(): IDLE", 415, 429, """
If the generator is already running, someone started it by hand: go to RUN (EXT). Otherwise, unless mode is OFF, reset the try counters and start for the first reason that applies, in this order: a manual start command, an exercise command, the inverter's request, an exercise that is due.
"""),
("tick(): pressing START and waiting for it to run", 431, 453, """
- **STARTING:** a stop command cancels. When the presses finish, go to CONFIRMING (in BLIND mode, assume it started).
- **CONFIRMING:** AC confirmed → count a good start (and an exercise if that was the reason) and go to RUNNING. A stop command presses STOP. After the start timeout with no AC, count a failed start and either wait to retry or, on the last try, FAULT with "Try 3/3 failed. No more tries".
"""),
("tick(): waiting to retry", 455, 464, """
Retrying only continues while it still makes sense: a demand start needs the request still on; manual and exercise starts keep going. If the generator turns up running, it was a late start → RUNNING. A stop command, or the reason going away, abandons the start. When the retry wait is over, try again.
"""),
("tick(): RUNNING", 466, 492, """
- **It stopped by itself:** record the run and an unexpected stop. Three in an hour → FAULT. If the inverter still wants power, restart straight away with fresh tries; otherwise go to IDLE.
- An exercise run that the inverter starts asking for becomes a demand run, so it isn't stopped after 5 minutes.
- **Stop when:** a stop command; the max run time is reached (if set); a demand run whose request has ended, once the minimum run time has passed ("battery charged"); an exercise run that has done its run time.
"""),
("tick(): pressing STOP and checking it stopped", 494, 508, """
- **STOPPING:** when the presses finish go to STOP CHECK (in BLIND mode, assume it stopped).
- **STOP CHECK:** AC gone → record the run and go to IDLE with "Stopped. Ran 42m". Still running after the stop timeout → press STOP again, up to 3 tries, then FAULT with "Stop 3/3 failed. Gen still on".
"""),
("tick(): running but started outside", 510, 518, """
The controller doesn't stop a generator someone else started unless told to. When it stops, record the run and go to IDLE. A stop command presses STOP. If the inverter starts asking for power, take it over as a demand run so the controller stops it when the request ends.
"""),
("tick(): FAULT", 520, 527, """
FAULT ends by itself only when the problem has visibly gone away: after a start or unexpected-stop fault, the generator running (someone started it) → alarm off, RUN (EXT); after a stop fault, the generator stopping → record the run, IDLE. Otherwise it stays in FAULT until Clear fault.
"""),
]
