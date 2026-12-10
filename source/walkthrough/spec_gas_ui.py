INTRO = """
The OLED screens and the menus you work with the knob and BACK button. The screen is 128 × 64 dots: a 9-dot title bar plus 6 lines of 16 characters. `main.py` passes each knob or button event to `event()`, and calls `draw()` 4 times a second.
"""

BLOCKS = [
("Header and time formats", 1, 20, """
- **`hms`** shows a length of time: `1h05m` from an hour up, otherwise `4m30s`.
- **`ago`** shows how long ago something happened, as short as possible for the LOG page: seconds under 2 minutes, minutes under 2 hours, hours under 2 days, then days.
"""),
("Menus and pages", 23, 28, """
The text of each menu, in order: the main menu, the Radio / pairing menu and the Reset menu. `PAGES` are the four home pages you turn through with the knob: STATUS, STATS, LOG, INFO. The code finds menu items by their position or the start of their text, so renaming one here can need a change further down.
"""),
("Screen state", 31, 47, """
What the screens remember between events:
- `page` = which home page; `level` = which screen (home, menu, settings, edit, radio, pair, profiles, reset, confirm, code); `sel` = highlighted line; `top` = first visible line of a long list.
- `flash_msg` / `flash_t` = a short message shown for 2 s across the bottom (**`flash`** sets it).
- `dirty_cfg` = a setting was changed but not saved yet; `confirm` and `code` hold the Yes/No question or the reset code being entered.
"""),
("Handling BACK", 49, 71, """
BACK (the button, or a long press of the knob) means "go back one level":
- on a home page it silences an alarm;
- while editing a setting, back to the settings list; while dialling a code, cancel;
- from Settings, save first if anything changed; from the Pair screen back to the Radio menu; from the other sub-menus back to the main menu with the right item highlighted;
- from the main menu or anything else, back to the home pages.
"""),
("Knob turns and clicks", 72, 126, """
What a turn or click does depends on the screen:
- **Home pages:** turning changes page; a click opens the main menu (and silences an alarm).
- **Lists** (main, radio, settings, profiles, reset): turning moves the highlight, stopping at the ends; a click chooses the item (`choose`).
- **Editing a setting:** turning changes the value (`G.adjust`) and marks settings as changed; a click goes back to the list. The new value is saved when you leave Settings.
- **Pair screen:** a click sends the pairing signal.
- **Reset code:** turning sets the current digit 0–9; a click accepts it. When all 3 digits are in and they match, the action runs; otherwise "Wrong code". Either way it returns to the menu it came from.
- **Yes/No:** turning swaps between No and Yes; a click on Yes runs the action and shows its result (or an error such as "only when IDLE"). Start, Stop and Exercise go back to the STATUS page afterwards.
"""),
("Profile list, reset codes and Yes/No", 128, 148, """
- **`profile_items`** builds the profile list: each name with `*` beside the one in use, "+ Add profile" while there are fewer than 4, and "< Back".
- **`ask_code`** protects the dangerous actions (Reset settings, Factory reset, Erase codes, replacing codes): it makes a random 3-digit code (100–999) and shows it, and you dial it in. A new code each time, so a stray press or a curious visitor can't trigger it.
- **`ask`** shows a Yes/No screen with the cursor starting on **No**, so an extra press does nothing.
"""),
("Choosing a menu item", 150, 235, """
- **Main menu:** Start, Stop and Exercise ask Yes/No, then queue the command for the controller. Clear fault/ack runs at once. Settings, Gen profile, Radio and Reset open their menus.
- **Reset menu:** Reset stats asks Yes/No; Reset settings and Factory reset need the 3-digit code.
- **Radio menu:**
  - Learn START/STOP queues a learn job (it runs in `main.py`'s loop) and shows "Hold fob 2x..." or "Hold fob OFF...".
  - Clone remote and New remote ID run straight away and show the result.
  - Pair to gen opens the pairing screen.
  - Send START/STOP sends one press.
  - Codes, no fob asks Yes/No, or needs the 3-digit code if working codes already exist (it would replace them). It is refused unless the controller is IDLE.
  - Erase codes always needs the 3-digit code and IDLE.
- **Profiles:** picking another profile asks "Use …?" (only in IDLE); "+ Add profile" asks, then adds "Generator N"; the one in use says "Already in use".
- **Settings:** a setting opens it for editing; the last line, "< Save & back", saves if anything changed.
"""),
("Drawing helpers", 237, 255, """
- **`title`** draws the white title bar with black text, and optional right-hand text such as `2/4`.
- **`rf_short`** is the short radio line: "RF clone ready", "RF own ID ready", "RF: no codes" or "RF: no CC1101".
- **`line`** draws one of the 6 lines (9 dots apart, below the title), cut to 16 characters; `inv` draws it white-on-black for a highlight.
"""),
("Home pages", 257, 311, """
`draw` clears the picture, then draws the current screen.
- **STATUS:** mode and state (TRY 1/3 while starting; flashing in FAULT); generator on/off and the request (YES, `...` while the start delay counts, or no); battery voltage; AC frequency or `AC --`; then run time, the next retry, the fault hint or the time to the next exercise; and the latest message, shown in two halves 3 s each if it is longer than 16 characters.
- **STATS:** good and failed starts, exercises, self-stops and faults, total run hours, last run length.
- **LOG:** the 6 newest events, newest at the top, each with its age. 12 characters fit after the age, so longer messages show in 12-character parts, 2.5 s each.
- **INFO:** version and time since boot; the IP address (or the Wi-Fi state); the profile name; run detect; the dry contact and battery; the radio line.
"""),
("Menus, code entry and profiles", 312, 329, """
- **Main and radio menus:** a title (MENU, or RF plus the profile name) and the list.
- **Reset code:** "To confirm, dial this code: 123", what you have dialled so far with the current digit in brackets, and the help lines.
- **Reset menu** and the **profile list** (with `in use/4` in the title).
"""),
("Pairing screen", 330, 344, """
Step-by-step pairing instructions that depend on the profile's pair signal:
- **WEN (ON+OFF):** battery switch on, press the generator's PAIR button once (red), then click the knob within 5 s to send ON+OFF.
- **Predator (START):** generator switch on, hold its START 10 s until the green LED, then click the knob to send START.

The last line shows whether codes are ready.
"""),
("Settings, Yes/No and the flash message", 345, 369, """
- **Settings:** the list of setting names with their values on the right, and "< Save & back". While editing, a box over the list shows the setting's name and `< value >`.
- **Confirm:** the question, then No and Yes with the chosen one highlighted.
- Finally, a flash message (if under 2 s old) is drawn as a white strip across the bottom.
"""),
("Scrolling lists", 371, 385, """
Shows 6 rows of a longer list. `top` moves so the highlighted line is always visible. For settings, each value is right-aligned and the name is cut to fit beside it in 16 characters. The highlighted row is drawn inverted.
"""),
]
