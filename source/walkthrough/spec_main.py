INTRO = """
The file that runs at power-on. It holds none of the controller's rules; it starts every part, connects them, and runs the loop that keeps them going. Each pass reads the inputs, lets `gas_core` decide, then carries out the result on the hardware (`gas_hw`), the screen (`gas_ui`) and the web page (`gas_web`).
"""

BLOCKS = [
('Imports and early Wi-Fi start', 1, 18, """
- The first line names the file, the firmware version (1.1.0) and the board.
- Loads MicroPython's built-in tools: `time` (clock), `json` (settings files), `machine` (pins, reset, watchdog) and `gc` (memory cleanup).
- Turns the Wi-Fi driver on **before** the other files load, so it gets the internal RAM it needs. This is the fix for "WiFi Out of Memory". If Wi-Fi fails here, it prints a message and the program carries on.
- `gc.collect()` frees leftover memory, then the three main files load under short names: `G` = logic, `H` = hardware, `U` = screens.
"""),
('File names', 20, 24, """
The five files the controller keeps on its own flash: settings, generators with their codes, counters, the event log, and the day charts (saved every 15 minutes so a restart doesn't wipe them). Written once here so the rest of the code uses the same names.
"""),
('Reading and writing files safely', 27, 46, """
- **`load_json`** reads a file; if it is missing or damaged it returns the default instead of crashing. That is why a new board starts with factory settings.
- **`save_json`** writes to `name.tmp`, deletes the old file, then renames the new one into place. A power cut while writing leaves the old file intact.
"""),
('The clock', 49, 58, """
The chip's millisecond counter wraps back to zero after a while. This class adds up the gaps between readings, so `now()` gives seconds since boot that always count up. Every timer in the program uses it.
"""),
('Remembering the exercise timer across a restart', 61, 81, """
- RTC memory survives a soft reset or a watchdog reset, but not a power cut.
- **`rtc_save`** stores the tag "GAS1" plus the seconds since the generator last ran (8 bytes).
- **`rtc_load`** reads it back at boot, only if the tag matches and the board did not just power up.
- The result: the exercise countdown carries on after a restart instead of starting again.
"""),
('Starting up: `App.__init__`', 84, 149, """
1. Start the clock and set up the outputs: the buzzer and both LEDs start **off**, and `all_off` makes sure the buzzer is silent.
2. Set up the inputs: dry contact, AC sense, battery voltage.
3. Load the settings and clean them (`sanitize_config` converts 1.0.0 names and fixes missing or out-of-range values), load the stats, start an empty event list, and load the saved day charts into three `History` objects: AC Hz, battery volts and the inverter's request.
4. Load the generators, copy the one in use's settings into the live settings, and save. If the settings file still had 1.0.0 names, save the converted file now, once.
5. `no_rf` is a spare, empty codes record used while there is no generator. Create the radio, giving it two small functions: where the current codes are (`rf`), and how to save them.
6. Read the RTC memory, then create the controller (the state machine), passing it the press function, the log, the stats and the time since the last run.
7. Set up the knob, its push-switch, the BACK button and the OLED (with the screen-flip setting).
8. Create the screens, then load the web code and start Wi-Fi.
9. Set every timer and flag to its starting value. `t_vbat` starts at -10 so the battery is read on the very first pass, before the first chart point. `setup` is the guided setup in progress (none), and `sp` is a second presser used only by its test presses.
10. Work out why the board started and write "Box started: firmware 1.1.0 (power on), Shop Predator", the radio's code details (to `log.txt` only, or "Radio module not found" to the History), and a note if 1.0.0 settings were converted.
11. Log when the next exercise run is due ("Next exercise run in 10 min"), and warn if the PIN is still 1234.
"""),
('Generator helpers', 151, 163, """
- **`rf`**: the radio codes of the generator in use, or the spare empty record when there is none. The radio always works on what this returns.
- **`gen_name`** and **`gen_make`**: the generator in use's name ("no generator" when there is none) and make.
"""),
('Pressing the remote', 165, 169, """
When the controller says "press START" or "press STOP", this sends that code by radio, held for the generator's Start hold or Stop hold time. The release needs nothing, because the radio stops sending by itself. The controller never touches the radio directly, which is how the same logic also runs in the tests and the simulator.
"""),
('The log', 171, 192, """
Each message is kept in memory (the last 40, for the History pages on the box and the web page), printed to Thonny, and added to `log.txt`. A `quiet` message (technical detail such as the radio code or the memory line) goes only to Thonny and `log.txt`, so the History stays readable. Once the file passes 16 KB it is cut down to the last 80 lines. `os.stat(...)[6]` is the file's size.
"""),
('Generators: switching and adding', 194, 229, """
- **`save_profiles`** writes `profiles.json`.
- **`profile_busy`**: generator changes are allowed only in IDLE or FAULT, so codes can't be swapped while one is running.
- **`select_profile`**: checks it isn't busy, logs it, switches (the old generator's settings are stored, the new one's applied), points the radio at the new codes, saves both files and logs the result.
- **`add_profile`**: the same checks, then adds a generator of that make with no codes yet. It returns the error (or None) and the new generator's number, which the guided setup needs.
"""),
('Guided setup: starting, its state and listening', 231, 263, """
The comment explains the idea: while a setup runs, the radio works on the setup's **own** codes record, so learning and test presses never touch the generator in use, and a setup is only allowed while idle, so a running generator always keeps its Stop code.
- **`setup_begin`**: refused unless idle. `gi` is a generator being taught again (or `None` for a new one). It copies that generator's settings, or the make's starting settings, into `setup` with an empty codes record, and points the radio at it.
- **`setup_state`**: what the web page needs to draw the setup: the make, how many presses of each button were heard, the verdict for each (fixed, rolling, noisy), whether it is listening right now, the last message, whether codes are ready, and the settings.
- **`setup_learn`**: queues a 1.5 s listen for one button; `do_pending` (block 18) does it on the next pass.
"""),
('Guided setup: codes, presses and test', 265, 295, """
- **`setup_use_codes`**: after both buttons were heard twice, send exactly what the remote sends (clone).
- **`setup_new_id`**: no remote: make a new remote ID from the make's known button values (`make_no_fob`); it must then be paired.
- **`setup_presses`**: for other generators, how the remote starts and stops it: `one` (one 0.5 s press), `two` (two presses) or `hold` (one 3 s press).
- **`sp_ms`**: how long to hold a test press: from the setup's settings while a setup runs, otherwise the live ones.
- **`setup_test`**: presses Start or Stop the way this generator needs, through the setup's own presser `sp`, so the controller's presser and state are left alone.
"""),
('Guided setup: finishing, cancelling and pairing', 296, 338, """
- **`setup_finish`**: teaching an existing generator again replaces its codes in place (and, for other generators, its press settings); adding a new one creates it with `add_profile`, then copies in the setup's codes and settings. Either way the setup ends, the radio points back at the generator in use, and both files are saved.
- **`setup_cancel`**: drops the setup, stops any test press and points the radio back at the generator in use.
- **`pair_send`**: sends the pairing signal for the setup's (or the in-use) generator's make: Predator holds START for 2.5 s; WEN presses ON and OFF together for 1 s.
"""),
('Renaming and deleting', 340, 352, """
- **`rename_profile`** renames and saves.
- **`delete_profile`** deletes (not the generator in use; see `Profiles.delete`), saves and logs it.
"""),
('Settings, stats and factory reset', 354, 390, """
- **`save_config`** copies the generator settings into the generator in use, saves both files, applies the screen-flip setting and logs it.
- **`save_stats` / `reset_stats`** save the counters, or set them all to zero.
- **`factory_reset`** has two levels, both refused unless idle. *Settings only* puts the defaults back but keeps your generators, their codes and timing. *Everything* deletes all five files, so the box comes back with no generators. Either way it sets `reboot_at` so the loop restarts the board 2 s later, after the web page has shown it worked.
"""),
('Memory check', 392, 408, """
Every 2 s: cleans up memory and adds up the free **internal** RAM (the Wi-Fi driver's memory), leaving out the 8 MB PSRAM block (`< 1000000`). It keeps the lowest value seen and writes the RAM line to `log.txt` every 600 s (10 min), quietly, so it doesn't fill the History. If Wi-Fi drops again, this line shows whether memory was the cause.
"""),
('Backup and restore', 410, 434, """
- **`backup`** puts settings (including Wi-Fi passwords and PIN), every generator with its codes and timing, and the stats into one bundle labelled with its type and version. The web page downloads it as a file.
- **`restore`** is refused unless idle. It checks the file is a "GenAutoStart backup" with generators, then runs its settings through `sanitize_config` (which also converts a 1.0.0 backup) and its generators through `Profiles` (which checks them and gives 1.0.0 profiles a make), so an old or hand-edited backup can't load bad values. Then it writes the three files and restarts 2 s later.
"""),
('Small helpers', 436, 473, """
- **`running_raw`**: "is the generator running?", answered by AC sense at the inverter. With the AC sense leads set to not connected, the controller ignores this and uses its own guess.
- **`beep`** asks for the buzzer to sound for a set time, if that sound is on in settings: `beep_start` for the short beep before a start, `beep_alarm` for the alarm.
- **`do_pending`** runs a queued Learn: it listens for 1.5 s while feeding the watchdog, decodes the code, then shows the result on the screen, writes it to the History in words ("Remote start: heard once, press it again", "Remote stop: heard twice, ok", "… changes its code, can't be copied"), the bare verdict quietly to `log.txt`, and sets the message the web page shows.
"""),
('One pass of the main loop: `step()` and `wake()`', 475, 561, """
`step()` runs about 100 times a second:

1. **Inputs:** `req` = "the inverter wants the generator", following your contact setting; then AC sense and the radio receiver.
2. **Every 2 s:** battery voltage and the memory check.
3. **Every second:** one reading each into the AC Hz, inverter and battery chart histories; when a new 15-minute day point is finished, `history.json` is saved.
4. The setup's own presser moves on, and the controller is told whether it is `ready`: a generator exists, no setup is running, and the radio has codes.
5. **`ctl.tick(...)`:** the controller gets the time, the request and whether AC is present, and decides what happens next. This is the line everything else supports.
6. **On a state change:** a short beep when a start press begins; stats saved at IDLE, RUNNING and FAULT; the display woken on FAULT.
7. **Every 30 s** the time since the last run goes to RTC memory; **every 10 min** the stats are saved.
8. **Buzzer:** an alarm sounds a pulsing 1.2 s burst every 15 s; a normal beep is a steady tone.
9. **LEDs:** RUN is solid while running and blinks while starting or stopping; FAULT blinks during an alarm and stays on once it is silenced.
10. **Knob and buttons** become events: `cw`, `ccw`, `click`, `back` (a long press and the BACK button both give `back`; `enc_rev` reverses the knob). If the screen was asleep, the first event only wakes it.
11. **Display:** sleeps after the time you set (never in FAULT) and is redrawn every 0.25 s.
12. **Last:** run any waiting job, restart if `reboot_at` has been reached, then handle any web page request (and retry Wi-Fi if it dropped).

**`wake()`** resets the screen-sleep timer; if the screen was off it turns it on and returns True, meaning "this press was only to wake it".
"""),
('`run()`: starting and protecting the loop', 563, 595, """
- **Safe mode:** if BACK or the knob is held at power-up (a pressed button reads 0), the controller doesn't start, leaving the board free for Thonny.
- Creates the `App`, then loops forever: one `step()`, a 10 ms pause, repeat.
- **Errors:** if a step fails it turns all outputs off, logs `ERR …`, waits 0.5 s and carries on.
- **Watchdog:** starts after 20 s with an 8 s timeout and is fed on every pass. If the program freezes, the chip restarts itself.
- **Stopping from Thonny (Ctrl-C):** the watchdog can't be switched off once started, so a timer keeps feeding it every second. That stops the board restarting 8 s later and Thonny showing "EOF".
"""),
('Start it', 598, 599, """
When the board runs this file at power-on, call `run()`.
"""),
]
