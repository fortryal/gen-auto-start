INTRO = """
The front panel: everything you see on the 1.3-inch screen and do with the knob and BACK button. `main.py` passes it each knob or button event and asks it to draw about 4 times a second; it reads the controller's state and settings, and calls back into `main.py` for actions such as switching generator, saving a setting or the add/teach steps. It was rewritten for 1.1.0 to match the web page: three home pages, one menu, and the same words.
"""

BLOCKS = [
('Header and imports', 1, 5, """
The comments describe the front panel: a 128 × 64 screen (16 characters × 7 lines of the built-in font), the knob (turn, press, hold) and BACK. On the home screen, turning flips between Status, History and About; pressing opens the menu. Every screen is one entry on a **stack**: pressing goes in, BACK (or holding the knob) comes back out. The choices and words match the web page. It uses `framebuf` (for the large letters) and `gas_core` (settings and states).
"""),
('Time formats', 8, 25, """
- **`hms`**: a duration as `45s`, `3m07s` or `2h05m`.
- **`ago`**: how long ago, as short as possible: `40s`, `12m`, `5h`, `3d`.
"""),
('Fitting text into 16 characters', 28, 47, """
- **`fit`** puts a label on the left and a value on the right of one 16-character line (`Start delay  10s`), cutting the label if needed.
- **`wrap`** breaks a longer text into 16-character lines at spaces, for the History list.
"""),
('Settings as the panel shows them', 49, 66, """
- **`SETTING_GROUPS`**: the five groups of Menu → Settings, the same as the web page: Running auto, Start/stop checks, Exercise runs, This box and Sound. Each setting has a short label, the word shown for 0 if 0 means something ("Off", "Never"), and a hint line for the edit screen ("Inverter asking").
- **`GEN_SETTINGS`**: the generator's own timing, shown under Menu → Generators → the generator → Timing.
"""),
('Words for choices and states', 67, 70, """
- **`CHOICE_TEXT`** shows the settings' stored values in plain words ("Conn" and "None" for the AC sense leads, for example).
- **`BIG`** is the word drawn in large letters on the Status page for each state: OFF, STARTING, RUNNING, STOPPING or ALARM (the retry wait still says STARTING).
- **`HOME_PAGES`**: three pages to turn through.
"""),
("Showing a setting's value", 73, 84, """
A choice gets its plain word; a 0 that means something gets its word ("Off"); on/off settings show On or Off; everything else uses `gas_core`'s `fmt_setting` (`9h00`, `0.5s`, `1.000`).
"""),
('Starting values and the flash message', 87, 98, """
- `st` is the screen stack, starting with the home screen on page 0 (Status).
- `flash_msg` is a short note shown for 2 s across the bottom line ("Saved", "Cancelled").
- `wz` holds where the panel's add / teach / connect steps are; the learning itself lives in `app.setup` in `main.py`, shared with the web page's way of doing it.
"""),
('The screen stack', 100, 117, """
- **`top`** is the screen being shown; **`push`** opens a new one on top (with its cursor at the first line); **`pop`** goes back one (never past home); **`home`** goes straight back to the home screen.
- **`idle`**: whether generator changes are allowed right now (only while idle or in an alarm).
"""),
('Lists: the menu, mode and generators', 119, 148, """
`items` builds the lines of whichever list is open. Each line is (label, what pressing it does, and optionally a value shown on the right).
- **Menu:** *Stop generator* while it is starting, running or stopping, otherwise *Start generator* (only with a generator); *Clear alarm* only in an alarm; *Exercise now* only when idle, in Automatic, with exercise runs on. Start, Stop and Exercise go through the No/Yes screen first. Then Mode (with its current value), Generators, Settings, History, Reset… and About.
- **Mode:** Automatic or Manual, the current one marked `*`.
- **Generators:** each generator (`*` = in use), then *+ Add generator* if there is room for another.
"""),
('Lists: one generator, timing, settings and reset', 149, 186, """
- **One generator:** *Use this* (or, for the one in use, *Send Start* and *Send Stop*); *Teach remote* (or *Connect again* if it uses the box's own remote ID); for a Predator or WEN, the other way (*New remote ID*, or *Teach remote*); *Timing…*; and *Delete*, which asks for a dialled code and isn't offered for the generator in use.
- **Timing:** that generator's seven settings with their values.
- **Settings:** the five groups, then the settings of the chosen group with their values. Pressing one opens the edit screen.
- **Reset:** *Clear history* (No/Yes), *Reset settings* and *Factory reset* (each needs a dialled code).
- Every list ends with *< Back*.
"""),
('Actions', 188, 240, """
- **`cmd`** sends a command to the controller (start, stop, clear, exercise, test presses), logs where it came from ("Box: Start pressed"; not for Clear alarm, which the controller logs itself), returns to the home screen and flashes a note. Start and Exercise first check there is a generator with codes ("No codes yet").
- **`set_mode`** saves Automatic or Manual.
- **`use_gen`** asks "Use …?" and switches generator (only while idle: "Stop it first").
- **`del_gen`** deletes a generator and goes back to the list.
- **`clear_hist`** zeroes the counters and empties the event list.
- **`edit_gen`** opens the edit screen for one of a generator's timing settings (not for the one in use while it is running).
- **`ask`** opens the No/Yes screen; **`code`** opens the dial-a-code screen with a random 3-digit number from 100 to 999, so a reset or delete can't happen by an accidental press.
"""),
('Add, teach and connect: getting around', 242, 276, """
The same steps as the web page's guided setup, drawn on the panel:
- **`wz_begin`** starts: for a new generator at "Which make?"; for an existing one it starts the shared setup (`app.setup_begin`) at the step asked for (teach, new ID or connect). Only while idle.
- **`wz_go`** moves to a step, optionally after a wait (`wait` seconds, then step `after`), used while presses are being sent.
- **`wz_end`** closes the steps with a note; **`wz_cancel`** also cancels the shared setup.
- **`wz_finish`** saves: a new generator gets an automatic name ("Predator 1", which you can change on the web page) and is added; an existing one has its remote updated.
"""),
('The steps: make and teaching the remote', 278, 314, """
`wz_def` describes the current step as (title, lines of text, options). The drawing and the knob both use it.
- **make:** Predator 5000, WEN DF452iX or Other; picking one starts the shared setup.
- **teach:** shows how many good presses of each button were heard ("Start: 1 of 2", then "ok"). While listening it says which button to press. *Listen Start* (then *Listen Stop*) asks for one 1.5 s listen. If either button turns out to change its code every press, it says the remote can't be copied. When both are done, *Next* uses the copied codes, then goes to "how does the remote start it" (other generators) or the test. For a Predator or WEN, before any press is heard, *No remote?* leads to a new remote ID.
"""),
('The steps: new remote ID and connecting', 315, 335, """
- **newid:** warns that the generator may forget its handheld remote (the Predator keeps only one), then *Make new ID* or back to *Teach remote*.
- **pair:** what to do on the generator (Predator: hold its switch 10 s until it flashes green; WEN: press its pairing button), then *Connect* sends the pairing signal and waits while it is sent.
- **didc:** "Did it connect?" Yes goes to the test; No offers *Try again*, *Teach remote* or *Cancel*.
"""),
('The steps: presses and testing', 336, 386, """
- **how / howstop** (other generators): one press, two presses, or press and hold, first for Start, then for Stop.
- **test:** *Start* presses Start the generator's way and waits long enough for the presses plus 3 s; *Skip test* saves without testing.
- **didstart:** "Did it start?" Yes: if AC sense is in use but no power was sensed, it says so (*Test again*, or *No AC sense*, which sets the AC sense leads to not connected); otherwise it presses Stop and finishes. No: suggests fuel and the switch, and for other generators offers trying one or two presses instead.
- **done:** "Add Predator 1. Use it now?"
"""),
('Moving on by itself', 387, 398, """
Called every time the screen is drawn: when a step's wait is over (for example the pairing signal has been sent), it moves to the next step, or after the test Stop, finishes.
"""),
('Knob and BACK: going back', 400, 417, """
`event` gets `cw`, `ccw`, `click` or `back` from `main.py`. **BACK** on the home screen silences the alarm (and flashes "Alarm silenced"); in the add/teach steps it cancels them; on the code screen it cancels ("Cancelled"); anywhere else it goes back one screen.
"""),
('Knob turns and presses', 418, 486, """
`d` is +1 or -1 for a turn. Then, depending on the screen on top:
- **home:** turning flips the page; pressing opens the menu (and silences an alarm).
- **list:** turning moves the cursor; pressing does that line's action.
- **edit:** turning changes the value with `adjust` (by its step, within its range); pressing saves it, to the generator's own settings or the box's, logs "Box: Start delay set to 20s", goes back and flashes "Saved". A generator's timing can't be saved while it is running.
- **ask (No/Yes):** turning picks No or Yes; pressing closes it and only acts on Yes. It always opens on No, so one stray press does nothing.
- **code:** turning picks a digit, pressing adds it; after three digits a right code runs the action, a wrong one flashes "Wrong code".
- **log:** turning scrolls the History; pressing closes it. **about:** pressing closes it.
- **steps:** turning picks an option, pressing does it.
"""),
('The value on the edit screen', 487, 490, """
The value being edited, as text, before it is saved.
"""),
('Drawing helpers', 492, 516, """
- **`title`**: a white bar across the top with black text (and an optional note on the right, such as `AUTO`).
- **`line`**: one of the 6 lines below the title, optionally white-on-black for the cursor.
- **`big`**: text at twice the size (8 characters across): the word is drawn small in a scratch buffer, then each dot is drawn as a 2 × 2 square.
"""),
("The Status page's last line", 518, 538, """
What happens next, in 16 characters: "Add one in Menu" with no generator; the run time while running; "Try 1/3" while starting; the retry countdown; "Stop try 1/3"; in an alarm, why ("Didn't start", "Didn't stop", "Stalled 3x"); "Manual mode"; or the time to the next exercise run.
"""),
('Drawing the home pages', 540, 580, """
`draw` is called 4 times a second. It first lets the steps move on, clears the picture, then draws the screen on top.
- **Status:** title bar with the mode; the state in large letters (NO GEN without a generator, STARTED instead of RUNNING without AC sense, blinking during an alarm); the generator's name; AC frequency (or none) and battery voltage; whether the inverter is asking; and the last line from above.
- **History:** start counts, hours run and exercise runs, a line, then the latest 2 events with how long ago, each on up to 2 lines.
- **About:** the box's name, firmware version, board revision, and the IP address (or the Wi-Fi state), plus "Radio not found" if the radio isn't answering.
"""),
('Drawing lists, edit, No/Yes and the code', 581, 627, """
- **Lists:** the title (with a count on Generators, or `*` on the generator in use), then up to 6 lines, scrolling so the cursor stays in view.
- **Edit:** the setting's name, the value in large letters, its hint, and "Turn, then press".
- **No/Yes:** the question on two lines and two boxes, the chosen one filled.
- **Code:** "Dial code 639 to confirm:", the digits entered so far and the one being chosen, and "BACK cancels".
"""),
('Drawing History, the steps and the flash note', 628, 650, """
- **History** (from the menu): newest first, 3 events at a time, each wrapped onto up to 2 lines, with a position count on the title bar.
- **Steps:** the step's title, its lines of text, and its options at the bottom with the cursor.
- **Flash note:** for 2 s after something happens, a white bar across the bottom line with the note centred.
"""),
]
