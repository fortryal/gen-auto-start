INTRO = """
Everything that touches the board's hardware: which ESP32 pin does what, the buzzer and LEDs, the dry-contact and AC-sense inputs, the battery voltage, the radio, the knob, the buttons and the OLED. The rest of the firmware never names a pin; it asks this file.
"""

BLOCKS = [
('Header and imports', 1, 6, """
The imports are MicroPython's pin, I2C and ADC tools, `framebuf` (a picture in memory for the OLED), the clock, and two of our files: `gas_core` (settings ranges) and `rf_proto` (remote codes).
"""),
('Pin map', 8, 15, """
Which ESP32 pin (GPIO number) connects to what on the board, matching the GPIO table in the build guide:
- buzzer 47, RUN LED 38, FLT LED 2;
- knob A 42, B 41, push-switch 40, BACK button 39;
- dry contact 48, AC sense 4, battery voltage 9 (analogue);
- OLED SDA 5, SCL 6;
- radio (E07 module): SPI clock 12, MOSI 11, MISO 13, chip select 10, GDO0 14 (transmit data), GDO2 21 (received data).

`VBAT_DIV` is the battery divider: R1 150 k over R2 6.8 k, so the battery voltage is (150 + 6.8) ÷ 6.8 = 23.06 times what the ESP32 pin sees. 60 V in becomes 2.6 V at the pin, inside its 3.3 V limit.
"""),
('Hard interrupts', 19, 26, """
An interrupt runs a small function the instant a pin changes, even if the main loop is busy (serving a web page, saving a file). "Hard" means it runs straight away; the "soft" kind waits in a small queue that can overflow and lose AC pulses or button presses. If this MicroPython can't do hard interrupts on that pin, it falls back to a soft one.
"""),
('Outputs', 29, 36, """
Sets up the buzzer and the two LEDs as outputs, all starting off (`value=0`). `all_off` silences the buzzer; `main.py` calls it at boot and after an error. The LEDs are set on every loop pass by `step()`, so they correct themselves within 10 ms.
"""),
('Inputs: setting up', 39, 48, """
- Dry contact and AC sense are inputs with pull-ups: they read 1 (high) unless something pulls them to ground.
- AC sense gets an interrupt on each rising edge; `ac_count` counts them.
- The battery pin is set up as an analogue input with 11 dB attenuation, which lets it measure up to about 3.1 V.
"""),
('Counting AC pulses', 50, 57, """
The optocoupler (U5) gives a pulse at every zero crossing of the AC, 2 per cycle. Its output rises slowly, and noise on that slow edge could count one crossing twice (the first board read 84 Hz on 60 Hz mains). So a pulse counts only if at least 4 ms (4000 µs) have passed since the last one; a half cycle is 8.3 ms at 60 Hz.
"""),
('Reading the inputs', 59, 82, """
- **`dry_closed`**: the inverter's relay pulls the pin to ground when closed, so 0 = closed.
- **`poll_ac`**: once a second, turns the pulse count into a frequency: pulses ÷ seconds ÷ 2. 120 pulses in a second = 60 Hz.
- **`ac_present`**: 20 Hz or more counts as AC present. With no AC the pin just sits high and the count is 0. It doesn't demand exactly 60 Hz because a generator's rough waveform can add or drop pulses.
- **`vbat`**: reads the pin 8 times and averages (smooths out noise), converts microvolts to volts, multiplies by the divider ratio and by your calibration (`vbat_cal` 1000 = ×1.000).
"""),
('Radio: setting up', 85, 103, """
- `load` and `save` come from `main.py`; `db` is the active profile's codes record.
- Starts the CC1101 chip driver (`cc1101.py`) on the radio pins. If the chip answers, it also sets up the ESP32's RMT, a hardware timer that plays a list of on/off times onto a pin with microsecond accuracy (`clock_div=80` = 1 µs per tick). That is how the remote code is sent exactly.
- If anything fails it prints "radio init …" and the rest of the controller still runs.
- **`ok`** = chip found and RMT ready.
"""),
('Radio: finding a code', 105, 118, """
- **`code`** returns the code to send for START or STOP from the profile's active codes. "BOTH" (WEN pairing) joins START and STOP into one code that looks like both buttons pressed together (`rf_proto.combine`).
- **`ready`** = both START and STOP codes exist.
"""),
('Radio: sending', 120, 140, """
- **`press`** works out how long one copy of the code takes (each bit is a short and a long pulse, plus the sync pulse and the gap), how many copies fill the press time (at least 3), builds the full on/off list (`rf_proto.build_pulses`), puts the chip in transmit and hands the list to the RMT. It returns at once; the RMT sends in the background. `t_busy` notes when sending will be done.
- **`poll`** (every loop): once that time has passed, waits for the RMT to finish and puts the chip back to idle.
"""),
('Radio: listening (capture)', 142, 171, """
Puts the chip in receive mode and records the received signal on GDO2 for 1.5 s: each time the level changes, it stores the old level and how long it lasted in µs, up to 3000 changes. The loop runs as fast as possible, so it only checks the clock and feeds the watchdog every 1024 passes. Then the chip goes back to idle and the list of pulses is returned for decoding.
"""),
('Radio: learning, cloning and new IDs', 173, 231, """
- **`learn`**: decodes the captured pulses (`rf_proto.analyze`). It needs the code repeated at least twice in the capture to trust it. The last 2 good captures for each button are kept.
- **`verdict`**: compares those 2 presses (`classify_presses`): the same both times = "fixed" (can be copied); different = rolling (can't be copied).
- **`use_clone`**: with fixed START and STOP codes, makes the controller send exactly what your fob sends (mode CLONE).
- **`use_new_id`**: keeps your fob's format and button values but makes a new random remote ID (mode NEWID), so the generator must be paired to it. `os.urandom` supplies the random bits.
- **`make_no_fob`**: makes a new ID using the known button values of the make being set up (Predator or WEN, from `NOFOB`), so no remote is needed; any other make gets "no known codes for this make". It stores each code twice so it counts as "fixed".
- **`erase`**: clears the profile's codes in place, because the profile owns that record.
"""),
('Radio: status text', 233, 238, """
The text shown in the boot log and on the web status page: "RF: no CC1101" if the chip isn't found, otherwise the mode and a short description of the START code, for example "RF CLONE 24b te343/1065 gap10ms" (24 bits, short and long pulses in µs, gap between copies).
"""),
('Knob (rotary encoder)', 241, 267, """
The knob has two switches, A and B, that open and close slightly out of step; which changes first tells the direction. Each change of A or B runs `_cb`: the old and new A/B states index `TABLE`, which adds +1, −1 or 0 (0 for an impossible jump from contact bounce). When both are back at rest (state 3, both high) after at least 2 steps one way, that counts as one click. **`take`** returns the clicks since last asked and resets the count.
"""),
('Buttons', 270, 315, """
Used for both the knob's push-switch and the BACK button.
- **`_edge`** (interrupt): ignores changes within 30 ms of the last one (contact bounce). Going to 0 = pressed, note the time; going back to 1 = released, count a click unless it was a long press.
- **`poll`** (every loop): if an edge was missed, catches up from the pin's settled state. Held for 1 s or more → returns "long" once (that is Back, so a firm ordinary press under 1 s still counts as a click). Otherwise returns "click" for each counted click.
"""),
('Display: setting up', 318, 341, """
The OLED is 128 × 64 dots. `buf` holds the picture in memory: 1 bit per dot, 1024 bytes. `framebuf` provides the drawing commands (text, lines, filled boxes) the screens use. Only the 1.3-inch SH1106 is supported (1.1.0 dropped the 0.96-inch SSD1306 option). Its memory is 132 columns wide, so the picture starts at column 2 (`col_off`). Setup errors leave `ok` False and the controller runs without a screen. **`cmd`** sends command bytes, each prefixed with 0x80 ("this is a command").
"""),
('Display: finding a working I2C speed', 343, 364, """
The ESP32-S3's hardware I2C lost long writes to some 1.3-inch modules, so this uses software I2C and tries speeds from 200 kHz down to 10 kHz. At each speed it looks for the display (address 0x3C or 0x3D) and sends 16 test writes of real picture data. The first speed where everything gets through is kept. If none works, it reports "no device".
"""),
('Display: start-up commands', 366, 381, """
Opens the bus, then sends the start-up sequence: display off, clock, 64 rows, no offset, the SH1106's charge pump on (0xAD 0x8B), the orientation, then contrast and timing values, and display on (unless it is meant to be asleep). **`_orient`** picks the two commands that set which way up the picture is; "Screen flip" swaps them.
"""),
('Display: flip and power', 383, 399, """
- **`set_flip`** sends the new orientation straight away when the setting changes.
- **`power`** turns the screen on or off (0xAF / 0xAE) for screen sleep; the picture in memory is kept.
"""),
('Display: sending the picture', 401, 423, """
- If the display isn't working, it tries to start it again every 2 s, so one plugged in late or with a loose lead comes back by itself.
- The picture is sent in 8 "pages", each a strip 8 dots tall. A page is sent only if it changed since last time, which keeps the loop quick at slow I2C speeds. Each page is sent in 4 pieces of 32 bytes, each prefixed with 0x40 ("this is picture data").
- A write error marks the display as failed, so the next `show` tries to restart it.
"""),
]
