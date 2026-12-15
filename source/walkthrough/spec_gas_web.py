INTRO = """
Wi-Fi and the web page. It joins your home Wi-Fi, or makes its own network if that fails. It serves the web page as one compressed file and answers the page's questions and commands through a small JSON API: the page itself does all the drawing in the browser, so the box only sends data. It is "non-blocking": each loop pass it handles at most one request and never waits for one, so the controller keeps running while you browse.
"""

BLOCKS = [
('Header and imports', 1, 6, """
The first line says what the file is: a non-blocking web server that serves the page (`www.gz`) and a small JSON API. It uses `socket` (network connections), `json`, `hashlib` and `binascii` (to make the login cookie) and `gas_core` (settings and state names).
"""),
('Reading values from the address', 9, 34, """
Values in an address (`/api/hist?r=h`) are coded: spaces as `+`, other characters as `%` and two hex digits (`%20`). **`unquote`** turns them back into normal text; **`parse_query`** splits `a=1&b=2` into a dictionary `{"a": "1", "b": "2"}`.
"""),
('The page file', 37, 37, """
The whole web page is one file on the board's flash: `www.gz`, an HTML page with its font and icons inside, gzip-compressed (about 60 KB). It is built on a PC from `source/web/` by `build.py`; the board never changes it.
"""),
('Starting values', 40, 54, """
`sock` is the listening connection; `sta` is the home Wi-Fi link, `ap` the controller's own network; `ip` its address; `mode` the Wi-Fi state (off, STA..., STA, AP, error). `tries` counts start attempts; `hdr` holds extra reply headers (the login cookie); `auth` whether this request is logged in; `body` holds what the browser sent with a POST; `pend` holds connections that have been accepted but haven't sent their request yet.
"""),
('Starting Wi-Fi and the web server', 56, 96, """
- Skipped if Wi-Fi and the web page are off in settings.
- Frees memory, closes any old connection, including ones still waiting.
- **Home Wi-Fi:** if a network name is set and fewer than 3 tries have failed, connect to it (`STA...` while connecting).
- **Own network:** otherwise, or after 3 failed tries, start the controller's own network and turn the home Wi-Fi radio off.
- Opens a listening socket on port 80 (the normal web port), non-blocking.
- Any error: print it, set mode "error" and note the time, so `poll` can retry.
"""),
("The controller's own network", 98, 111, """
Starts the access point named after the box (GenAutoStart by default) with WPA2 (`authmode=3`). WPA2 needs a password of at least 8 characters and the ESP32 refuses shorter ones, so a short `ap_pass` is replaced with "generator" (the web page never lets you set one that short). Two spellings of the network-name setting are tried, for different MicroPython versions. Its address is 192.168.4.1.
"""),
('Handling one request', 113, 198, """
Called every loop pass:
1. **No server:** after an error, retry every 20 s (after 3 failed tries it uses its own network).
2. **Connecting:** once connected, note the IP address; after 30 s without a connection, also start its own network so the box is always reachable.
3. **Any visitor?** A new connection is accepted without waiting and put in `pend` (at most 4). Browsers often open spare connections in advance and send nothing on them; the box used to wait up to 2 s on each, which froze the knob and screen, so now each pass only checks whether a request has arrived. One silent for 5 s is closed. If nothing has arrived, return at once.
4. **Read the request.** Once it has arrived, the connection switches to normal (2 s limit) for the rest. A POST (a command, a setting, or a backup being restored) also reads the body the browser sent, up to 32 KB.
5. Take the path and the values after `?`, the `gas=` login cookie, and `If-None-Match` (which copy of the page the browser already has).
6. The page itself goes to `send_page`. Everything else goes to **`route`**, and its answer is sent back in 1 KB pieces with "don't cache", so the status is always fresh.
7. Errors are printed, and the connection is always closed.
"""),
('Who may change things', 200, 217, """
The comment sums it up. Anyone who can reach the page can see the status; changing anything needs either:
- **the box's own Wi-Fi** (an address starting `192.168.4.`) once its password has been changed from "generator": the Wi-Fi password is the protection; or
- **the login cookie**: `token` is the first 24 hex digits of a SHA-256 hash of the PIN and the box's Wi-Fi password. The browser gets it when you enter the PIN, and it stops working as soon as either is changed, which logs out every other browser.
"""),
('Sending the page', 219, 239, """
The page is never held in memory whole: `send_page` reads `www.gz` from flash and sends it 1 KB at a time, labelled as gzip so the browser unpacks it. If the file is missing, it says so in plain text. The **ETag** is the firmware version plus the file size: the browser keeps its copy and asks "do you still have this one?"; if nothing changed the box answers 304 (no page sent), so the page opens instantly and the box's memory and Wi-Fi are spared.
"""),
('The API, state names and secrets', 241, 255, """
The comment lists every address the page uses (all answers are JSON):
- **`/api/status`** everything the page shows, asked once a second; **`/api/hist`** the hour or day chart points.
- **`/api/login`**, **`/api/logout`**, **`/api/cmd`** (start, stop, exercise, clear, ack), **`/api/set`** (settings), **`/api/gen`** (a generator: use, rename, delete, send, timing), **`/api/setup`** (the guided setup's steps), **`/api/reset`**, and the backup, log and restore files.

`STATES` folds the controller's nine states into the six the page shows (both "pressing" and "waiting" are STARTING, for example). `WHY` turns the run's reason into a short code the page puts in words ("the inverter asked for power", "exercise run", "you started it"). `SECRET` lists the settings that are never sent to the page: both Wi-Fi passwords and the PIN.
"""),
('The generator list', 257, 268, """
One entry per generator for the Generators page: name, make, its own settings, whether it has both codes (`ready`), where they came from (`own` = the box's new remote ID, `clone` = a copy of the handheld remote, `learned` for other generators), the Start and Stop bits, the pulse lengths, and the 20-bit remote ID as 5 hex digits (`B49B3`).
"""),
('Status data', 270, 294, """
Everything the page shows, in one answer: the state and the alarm; the mode; why it is running; the start and stop try counts; how long the current state, the run, the inverter's request (or its end) and the power (or its absence) have lasted, which is what the page's countdowns ("Starting in 5s") are built from; AC Hz and battery volts with their last-minute readings for the charts; the time to the next exercise run; radio health; the generators and which is in use; the settings without the secrets; whether the PIN or the box's Wi-Fi password is still the default (for the warnings); whether this browser is logged in; the counters; the guided setup's state; the event list (seconds ago, message); the IP address and Wi-Fi mode.
"""),
('Answers', 296, 302, """
Every API answer is a small JSON object: **`ok`** gives `{"ok": true, "msg": …}` plus any extra fields, **`err`** gives `{"ok": false, "msg": …}`. The page shows `msg` in a short note at the bottom.
"""),
('route(): status, charts, login and logout', 304, 329, """
- Works out whether this request may change things (`authorized`) and reads the JSON body, if any (except for a restore, whose body is the backup file itself).
- **`/api/status`** and **`/api/hist`** answer anyone. The hour or day view returns the `[lowest, average, highest]` points for all three charts.
- **`/api/login`**: a wrong PIN gets "That PIN is wrong. Try again."; the right one sets the cookie for a year and logs "Web page: logged in". The default 1234 works too; the page then warns on Home.
- **`/api/logout`** clears the cookie.
- Every other `/api/` address answers "locked" unless the request is authorized.
"""),
('route(): commands, settings, generators and resets', 330, 354, """
- **`/api/cmd`**: one of start, stop, exercise, clear, ack, passed to the controller and logged in plain words ("Web page: Start pressed"; Clear alarm is logged by the controller itself).
- **`/api/set`**, **`/api/gen`** and **`/api/setup`** hand over to the three functions below.
- **`/api/reset`**: `hist` clears the counters and the event list; `set` (settings only) and `all` (everything) call `factory_reset`, which refuses unless idle and restarts the box.
"""),
('route(): backup, log and restore', 355, 372, """
- **`/api/backup`** sends `backup()` as a file named `GenAutoStart_backup.json` (the extra header makes the browser download it).
- **`/api/log`** sends `log.txt` as `GenAutoStart_log.txt`.
- **`/api/restore`**: the body must be valid JSON, then `restore()` checks it is a backup from this kind of box and restarts. Anything else gets "That file isn't a backup from this box."
- Any other address: "not found".
"""),
('Saving settings', 374, 411, """
Checks every value before anything is kept:
- Numbers and choices from the settings table: a choice must be one of its choices; a number must be a whole number (then `sanitize_config` clamps it to its range). Turning Wi-Fi off restarts the box.
- Text settings: the box's Wi-Fi password must be at least 8 characters and not "generator"; the PIN 4 to 8 digits; a home Wi-Fi password at least 8 characters (or empty, for an open network). Changing the Wi-Fi, the box's password or its name restarts the box 2 s later.
- An unknown key is refused.
Then it saves. If the PIN or box Wi-Fi password changed, this browser gets the new cookie straight away (every other browser is logged out).
"""),
('Generator commands', 413, 455, """
`i` is the generator's number. Each action uses the functions in `main.py`:
- **use**: switch to it (only while idle).
- **rename** and **delete** (not the one in use).
- **send**: one press of Start or Stop, only for the generator in use (the controller's test press).
- **timing**: changes that generator's own settings. Refused for the one in use while it is running. Only `PROFILE_KEYS` are accepted, each checked; for the generator in use the new values are applied to the controller at once, then everything is saved.
"""),
('Guided setup commands', 457, 490, """
The web page's Add / Teach again / Connect steps, one action each:
- **begin**: start a setup for a new generator of a make, or for an existing one (`gi`), whose make is then used.
- **learn**: listen for one button press (`START` or `STOP`).
- **clone**: use the copied codes; **newid**: make a new remote ID; **pair**: send the pairing signal.
- **presses**: how the remote starts and stops it (one, two, hold); **test**: press Start or Stop the generator's way.
- **finish** (with the name, and whether to use it now) and **cancel**.
Any step except begin needs a setup running, otherwise "No setup running. Start again."
"""),
]
