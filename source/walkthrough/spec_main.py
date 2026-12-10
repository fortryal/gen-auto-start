INTRO = """
The file that runs at power-on. It holds none of the controller's rules; it starts every part, connects them, and runs the loop that keeps them going. Each pass reads the inputs, lets `gas_core` decide, then carries out the result on the hardware (`gas_hw`), the screen (`gas_ui`) and the web page (`gas_web`).
"""

BLOCKS = [
("Imports and early Wi-Fi start", 1, 18, """
- Loads MicroPython's built-in tools: `time` (clock), `json` (settings files), `machine` (pins, reset, watchdog) and `gc` (memory cleanup).
- Turns the Wi-Fi driver on **before** the other files load, so it gets the internal RAM it needs. This is the fix for "WiFi Out of Memory". If Wi-Fi fails here, it prints a message and the program carries on.
- `gc.collect()` frees leftover memory, then the three main files load under short names: `G` = logic, `H` = hardware, `U` = screens.
"""),
("File names", 20, 23, """
The four files the controller keeps on its own flash: settings, generator profiles with their codes, counters, and the event log. Written once here so the rest of the code uses the same names.
"""),
("Reading and writing files safely", 26, 45, """
- **`load_json`** reads a file; if it is missing or damaged it returns the default instead of crashing. That is why a new board starts with factory settings.
- **`save_json`** writes to `name.tmp`, deletes the old file, then renames the new one into place. A power cut while writing leaves the old file intact.
"""),
("The clock", 48, 57, """
The chip's millisecond counter wraps back to zero after a while. This class adds up the gaps between readings, so `now()` gives seconds since boot that always count up. Every timer in the program uses it.
"""),
("Remembering the exercise timer across a restart", 60, 80, """
- RTC memory survives a soft reset or a watchdog reset, but not a power cut.
- **`rtc_save`** stores the tag "GAS1" plus the seconds since the generator last ran (8 bytes).
- **`rtc_load`** reads it back at boot, only if the tag matches and the board did not just power up.
- The result: the exercise countdown carries on after a restart instead of starting again.
"""),
("Starting up: `App.__init__`", 83, 132, """
1. Start the clock and set up the outputs: the buzzer and both LEDs start **off**, and `all_off` makes sure the buzzer is silent.
2. Set up the inputs: dry contact, AC sense, battery voltage.
3. Load the settings and clean them (`sanitize_config` fixes missing or out-of-range values), load the stats, start an empty event list.
4. Load the profiles, copy the active profile's settings into the live settings, and save.
5. Create the radio, giving it two small functions: where the current codes are, and how to save them.
6. Read the RTC memory, then create the controller (the state machine), passing it the press function, the log, the stats and the time since the last run.
7. Set up the knob, its push-switch, the BACK button and the OLED.
8. Create the screens, then load the web code and start Wi-Fi.
9. Set every timer and flag to its starting value.
10. Work out why the board started and write the `Boot v1.0.0 (…)` log line.
11. Log when the next exercise run is due, and warn if the web PIN is still the default.
"""),
("Pressing the remote", 134, 138, """
When the controller says "press START" or "press STOP", this sends that code by radio for the press length in your settings. The release needs nothing, because the radio stops sending by itself. The controller never touches the radio directly, which is how the same logic also runs in the simulator.
"""),
("The log", 140, 159, """
Each message is kept in memory (the last 40, for the OLED LOG page and the web page), printed to Thonny, and added to `log.txt`. Once the file passes 16 KB it is cut down to the last 80 lines. `os.stat(...)[6]` is the file's size.
"""),
("Profiles and pairing", 161, 234, """
- **`pair_send`** sends the pairing signal for the profile's generator: Predator holds START for 2.5 s, WEN presses ON+OFF for 1 s.
- **`save_profiles`** writes `profiles.json`.
- **`profile_busy`**: profile changes are allowed only in IDLE or FAULT, so codes can't be swapped while the generator runs.
- **`select_profile` / `add_profile`**: check it isn't busy, log it, make the change, point the radio at the new codes, save both files, log the result.
- **`copy_codes`**: checks it isn't busy, the source profile is valid and has codes. Converting the codes to JSON text and back makes a fully separate copy; they are replaced in place because the radio holds that exact record.
- **`rename_profile` / `delete_profile`**: make the change and save; delete also logs it.
"""),
("Settings, stats and factory reset", 236, 272, """
- **`save_config`** copies the generator settings into the active profile, saves both files, applies the OLED flip setting and logs it.
- **`save_stats` / `reset_stats`** save the counters, or set them all to zero.
- **`factory_reset`** has two levels. *Settings only* puts the defaults back but keeps your profiles and codes. *Everything* deletes all four files. Either way it sets `reboot_at` so the loop restarts the board 2 s later, after the web page has shown "done".
"""),
("Memory check", 274, 290, """
Every 2 s: cleans up memory and adds up the free **internal** RAM (the Wi-Fi driver's memory), leaving out the 8 MB PSRAM block (`< 1000000`). It keeps the lowest value seen, shows both on `/api`, and writes the RAM line to the log every 600 s (10 min). If Wi-Fi drops again, this line shows whether memory was the cause.
"""),
("Backup and restore", 292, 319, """
- **`backup`** puts settings (including Wi-Fi passwords and PIN), every profile with its codes, and the stats into one bundle labelled with its type and version. The web page downloads it as a file.
- **`restore`** checks the file is a "GenAutoStart backup" with profiles, starts from the defaults, lays the backup's settings on top and cleans them, so an old or hand-edited backup can't load bad values. Then it writes the three files and restarts 2 s later.
"""),
("Small helpers", 321, 349, """
- **`running_raw`**: "is the generator running?", answered by AC sense at the inverter. In BLIND mode the controller ignores this and uses its own guess.
- **`beep`** asks for the buzzer to sound for a set time, if the buzzer is on in settings.
- **`do_pending`** runs a job a menu queued; today the only job is Learn. It listens for 1.5 s while feeding the watchdog, decodes the code, then shows the result on the OLED, writes the log and sets the message for the web Radio page.
"""),
("One pass of the main loop: `step()` and `wake()`", 351, 428, """
`step()` runs about 100 times a second:

1. **Inputs:** `req` = "the inverter wants the generator", following your CLOSED/OPEN setting; then AC sense and the radio receiver.
2. **Every 2 s:** battery voltage and the memory check.
3. **`ctl.tick(...)`:** the controller gets the time, the request and whether AC is present, and decides what happens next. This is the line everything else supports.
4. **On a state change:** a short beep when a start press begins; stats saved at IDLE, RUNNING and FAULT; the display woken on FAULT.
5. **Every 30 s** the time since the last run goes to RTC memory; **every 10 min** the stats are saved.
6. **Buzzer:** an alarm sounds a pulsing 1.2 s burst every 15 s; a normal beep is a steady tone.
7. **LEDs:** RUN is solid while running and blinks while starting or stopping; FLT is on in FAULT and blinks during an alarm.
8. **Knob and buttons** become events: `cw`, `ccw`, `click`, `back` (a long press and the BACK button both give `back`; `enc_rev` reverses the knob). If the screen was asleep, the first event only wakes it.
9. **Display:** sleeps after the time you set (never in FAULT) and is redrawn every 0.25 s.
10. **Last:** run any waiting job, restart if `reboot_at` has been reached, then handle any web page request (and retry Wi-Fi if it dropped).

**`wake()`** resets the screen-sleep timer; if the screen was off it turns it on and returns True, meaning "this press was only to wake it".
"""),
("`run()`: starting and protecting the loop", 431, 463, """
- **Safe mode:** if BACK or the knob is held at power-up (a pressed button reads 0), the controller doesn't start, leaving the board free for Thonny.
- Creates the `App`, then loops forever: one `step()`, a 10 ms pause, repeat.
- **Errors:** if a step fails it turns all outputs off, logs `ERR …`, waits 0.5 s and carries on.
- **Watchdog:** starts after 20 s with an 8 s timeout and is fed on every pass. If the program freezes, the chip restarts itself.
- **Stopping from Thonny (Ctrl-C):** the watchdog can't be switched off once started, so a timer keeps feeding it every second. That stops the board restarting 8 s later and Thonny showing "EOF".
"""),
("Start it", 466, 467, """
When the board runs this file at power-on, call `run()`.
"""),
]
