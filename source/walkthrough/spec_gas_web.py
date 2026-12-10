INTRO = """
Wi-Fi and the controller's web page. It joins your home Wi-Fi, or makes its own network if that fails, and serves simple pages: status with buttons, the Radio / learn page with the generator profiles, Settings with backup and reset, the log, and `/api` (the status as JSON). It is "non-blocking": each loop pass it handles at most one request and never waits for one, so the controller keeps running while you browse.
"""

BLOCKS = [
("Header and imports", 1, 6, """
It uses `socket` (network connections), `json`, `hashlib` and `binascii` (to make the login cookie) and `gas_core` (settings and state names).
"""),
("Reading web form values", 9, 34, """
When you press a button or save a form, the browser sends the values in the address, coded: spaces as `+`, other characters as `%` and two hex digits (`%20`). **`unquote`** turns them back into normal text; **`parse_query`** splits `a=1&b=2` into a dictionary `{"a": "1", "b": "2"}`.
"""),
("Radio commands and safe text", 37, 41, """
- **`RADIO_CMDS`** lists the radio buttons the web page can send: learn START/STOP, clone, new ID, pair, send START/STOP, make codes.
- **`esc`** makes text safe to put in a page: `&`, `<`, `>` and quotes become codes, so a profile name or log message can't break the page or inject code.
"""),
("Page style", 44, 49, """
The CSS (look) shared by every page: a narrow column for phones, blue buttons (`b`), red (`r`) and green (`g`) versions, a yellow warning box (`w`), a bordered box for each profile (`pf`) and a row that keeps an input and its button side by side (`fr`).
"""),
("Starting values", 52, 65, """
`sock` is the listening connection; `sta` is the home Wi-Fi link, `ap` the controller's own network; `ip` its address; `mode` the Wi-Fi state shown on INFO (off, STA..., STA, AP, error). `tries` counts start attempts; `hdr` holds extra reply headers (the login cookie); `body` holds an uploaded backup.
"""),
("Starting Wi-Fi and the web server", 67, 104, """
- Skipped if Wi-Fi/web is off in settings.
- Frees memory, closes any old connection.
- **Home Wi-Fi:** if a network name is set and fewer than 3 tries have failed, connect to it (`STA...` while connecting).
- **Own network:** otherwise, or after 3 failed tries, start the controller's own network and turn the home Wi-Fi radio off.
- Opens a listening socket on port 80 (the normal web port), non-blocking.
- Any error: print it, set mode "error" and note the time, so `poll` can retry.
"""),
("The controller's own network", 106, 119, """
Starts the access point named after the controller (GenAutoStart by default) with WPA2 (`authmode=3`). WPA2 needs a password of at least 8 characters and the ESP32 refuses shorter ones, so a short `ap_pass` is replaced with "generator". Two spellings of the network-name setting are tried, for different MicroPython versions. Its address is 192.168.4.1.
"""),
("Handling one request", 121, 175, """
Called every loop pass:
1. **No server:** after an error, retry every 20 s (after 3 failed tries it uses its own network).
2. **Connecting:** once connected, note the IP address; after 30 s without a connection, also start its own network so the box is always reachable.
3. **Any visitor?** If no browser is waiting, return at once.
4. **Read the request** (2 s limit). A POST (backup restore) also reads the uploaded body, up to 32 KB.
5. Take the page path and the values after `?`, and the `gas=` login cookie.
6. **`route`** decides the answer; send it back in 1 KB pieces with "don't cache" so the status is always fresh.
7. Errors are printed, and the connection is always closed.
"""),
("Who may press buttons", 177, 200, """
- **`token`** makes the login cookie: a fingerprint (SHA-256) of the PIN and the Wi-Fi password, cut to 24 characters. Changing either one changes it, which logs every phone out.
- **`on_own_wifi`**: addresses starting 192.168.4. are on the controller's own network.
- **`authorized`**: on its own network, knowing the Wi-Fi password is enough once it has been changed from the default; elsewhere the browser needs the right cookie, and only once the PIN has been changed from 1234.
- **`login_box`**: with the default PIN it says the buttons are locked and points to Settings; otherwise it shows a PIN box and Log in button.
"""),
("Status data", 202, 212, """
Collects everything the status page and `/api` show: profile, mode, state, running, request, alarm, message, run time, time to exercise, AC frequency, battery, start attempt, stats, radio, display (with its I2C speed), time since boot, and the internal RAM free now and at its lowest.
"""),
("route(): login, logout, API and commands", 214, 246, """
Works out who is asking (`auth`), whether a PIN was given with the request, and so whether actions are `allowed`. Then by path:
- **/login** checks the PIN, sets a cookie that lasts a year, and logs it. **/logout** clears the cookie.
- **/api** returns the status as JSON.
- **/cmd** runs a button: start, stop, exercise, clear and ack go to the controller; radio buttons go to `radio_cmd`. Without permission it explains why (locked by the default PIN, or not logged in).
"""),
("route(): factory reset, profiles and saving settings", 247, 288, """
- **/factory** needs permission and the word typed in its box: RESET for settings only, ERASE for everything. Then it resets and says the Wi-Fi will be back to GenAutoStart / generator / PIN 1234.
- **/profile** needs permission, then goes to `profile_cmd`.
- **/save** needs the login or the current PIN. Each value is checked: choices must be one of the options, numbers must be numbers, text is cut to 64 characters, and a blank password or PIN box means "keep the current one". Then everything is cleaned by `sanitize_config` and saved. Wi-Fi changes apply after a restart.
"""),
("route(): pages, backup, log and restore", 289, 321, """
- **/radio** and **/settings** show those pages.
- **/backup**, **/logfile** and **/restore** need permission.
- **/backup** downloads the backup as a file named after the controller.
- **/logfile** downloads `log.txt` plus the recent events.
- **/restore** needs RESTORE typed, reads the uploaded file and passes it to `main.py`'s `restore`, which restarts the board.
- **/log** shows the recent events as a table; any other path shows the status page.
"""),
("The status page", 323, 358, """
A table of the status values, then Start, Stop, Exercise and Clear fault buttons. Without permission the buttons are hidden and a warning or the login box is shown instead. On its own network with the default Wi-Fi password it also warns to change it. The page reloads itself every 10 s. Links at the bottom go to Settings, Radio, Log and JSON (and Log out).
"""),
("Radio buttons from the web page", 360, 387, """
- **Learn:** queues the learn job, as the OLED menu does, then sends you back to the Radio page after 4 s to see the result.
- **Clone / new ID / pair / send:** run straight away.
- **Make codes:** refused unless IDLE, and needs REPLACE typed if the profile already has codes.

Each result is logged and shown with a Back to Radio button.
"""),
("Profile buttons from the web page", 389, 428, """
- **use:** switch to profile n.
- **add:** add a profile with the name and generator make chosen (blank name = "Generator N"), and switch to it.
- **rename:** rename profile n.
- **copy:** copy codes from another profile; needs REPLACE typed if this profile already has codes.
- **delete:** needs DELETE typed.

The result is logged, then the page returns to Radio after 2 s.
"""),
("The profile boxes", 430, 463, """
One bordered box per profile: ▶ and "(in use)" on the active one, its codes (clone, own ID, no codes) and its START/STOP press counts. When logged in, each box has Rename; the others also have "Use this profile" and Delete (with its DELETE box); the active one has the Copy codes row. Below, while there are fewer than 4, an "Add a profile" form with the name and the generator make (Copy current, Predator, WEN). A warning shows when profiles can't be switched because the controller isn't IDLE.
"""),
("Copy codes row and pairing steps", 465, 482, """
- **`copy_row`** lists the other profiles that have codes, with a REPLACE box if this profile already has codes. With no other profile holding codes, the row isn't shown.
- **`pair_steps`** gives the pairing instructions for the profile's generator: WEN (press the generator's pairing button, then Pair within 5 s to send ON+OFF) or Predator (hold Engine Start/Stop 10 s until it flashes green, then Pair to send START for 2.5 s).
"""),
("The Radio / learn page", 484, 535, """
- A table: the radio module, how far learning has got for each button (not learned yet, 1 press, fixed or rolling), the last learn result, and what the controller sends (clone, own ID, or nothing yet).
- Not logged in: the profile boxes, the table and the login box only.
- Logged in, in steps: 1. learn from your remote (with how to hold it and what fixed/rolling mean); 2. use the remote's codes (clone); 3. test with Send START / Send STOP. Then two fold-out sections: a separate remote ID with the pairing steps, and "No fob to learn from?" with Make codes without a fob (and a REPLACE box if codes exist).
"""),
("The Settings page", 537, 581, """
- One row per setting from the settings table: a drop-down for choices, a number box with its unit and range for the rest. A `*` marks settings that belong to the generator profile.
- Then the text settings. The passwords and PIN are never shown to someone who isn't logged in; their boxes are left empty ("leave blank to keep").
- Not logged in, Save needs the current PIN.
- **Backup:** Download backup and Download log buttons. Restore: choose the file, type RESTORE, press Restore; a small script reads the file in the phone and sends it to `/restore`, then shows the answer.
- **Reset:** the two reset forms, each needing its word typed.
"""),
("Wrapping a page", 583, 585, """
Puts any page's content inside the same frame: the phone-friendly viewport, the title "Gen Auto-Start" and the shared CSS. Returns it as bytes, ready to send.
"""),
]
