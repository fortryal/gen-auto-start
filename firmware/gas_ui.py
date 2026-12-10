# gas_ui.py - OLED pages and menu system (128x64, 16 chars x 8 lines)
import gas_core as G


def hms(s):
    s = int(s)
    if s >= 3600:
        return "%dh%02dm" % (s // 3600, (s % 3600) // 60)
    return "%dm%02ds" % (s // 60, s % 60)


def ago(s):
    s = int(s)
    if s < 120:
        return "%ds" % s
    if s < 7200:
        return "%dm" % (s // 60)
    if s < 172800:
        return "%dh" % (s // 3600)
    return "%dd" % (s // 86400)


MAIN_MENU = ("Start generator", "Stop generator", "Exercise now", "Clear fault/ack",
             "Settings", "Gen profile", "Radio / pairing", "Reset...", "< Back")
RADIO_MENU = ("Learn START (2x)", "Learn STOP (OFF)", "Clone remote", "New remote ID",
              "Pair to gen", "Send START", "Send STOP", "Codes, no fob", "Erase codes", "< Back")
RESET_MENU = ("Reset stats", "Reset settings", "Factory reset", "< Back")
PAGES = ("STATUS", "STATS", "LOG", "INFO")


class UI:
    def __init__(self, app):
        self.app = app
        self.page = 0
        self.level = "home"      # home | menu | test | settings | edit | confirm
        self.sel = 0
        self.top = 0
        self.flash_msg = None
        self.flash_t = 0
        self.dirty_cfg = False
        self.log_off = 0
        self.confirm = None
        self.code = None

    def flash(self, msg, now):
        self.flash_msg = msg
        self.flash_t = now

    # ---------------------------------------------------------------- input
    def event(self, ev, now):
        a = self.app
        lv = self.level
        if ev == "back":
            if lv == "home":
                if a.ctl.alarm:
                    self.flash("Alarm silenced", now)
                a.ctl.cmd("ack")
            elif lv == "edit":
                self.level = "settings"
            elif lv == "code":
                self.level, self.sel = self.code["back"]; self.flash("Cancelled", now)
            elif lv in ("settings", "radio", "pair", "profiles", "reset"):
                if lv == "settings" and self.dirty_cfg:
                    a.save_config(); self.dirty_cfg = False; self.flash("Settings saved", now)
                if lv == "pair":
                    self.level = "radio"; self.sel = 4
                else:
                    self.level = "menu"; self.sel = {"settings": 4, "profiles": 5, "radio": 6, "reset": 7}[lv]
            else:
                self.level = "home"
            return
        if lv == "home":
            if ev in ("cw", "ccw"):
                self.page = (self.page + (1 if ev == "cw" else -1)) % len(PAGES)
                self.log_off = 0
            elif ev == "click":
                if a.ctl.alarm:
                    a.ctl.cmd("ack")
                self.level = "menu"; self.sel = 0; self.top = 0
        elif lv in ("menu", "radio", "settings", "profiles", "reset"):
            if lv == "profiles":
                n = len(self.profile_items())
            else:
                n = {"menu": len(MAIN_MENU), "radio": len(RADIO_MENU), "settings": len(G.SPEC) + 1,
                     "reset": len(RESET_MENU)}[lv]
            if ev == "cw":
                self.sel = min(n - 1, self.sel + 1)
            elif ev == "ccw":
                self.sel = max(0, self.sel - 1)
            elif ev == "click":
                self.choose(now)
        elif lv == "edit":
            key = G.SPEC[self.sel][0]
            if ev in ("cw", "ccw"):
                G.adjust(a.cfg, key, 1 if ev == "cw" else -1)
                self.dirty_cfg = True
            elif ev == "click":
                self.level = "settings"
        elif lv == "pair":
            if ev == "click":
                self.flash(a.pair_send(), now)
        elif lv == "code":
            c = self.code
            if ev in ("cw", "ccw"):
                c["digit"] = (c["digit"] + (1 if ev == "cw" else -1)) % 10
            elif ev == "click":
                c["got"].append(str(c["digit"])); c["digit"] = 0
                if len(c["got"]) == len(c["code"]):
                    if "".join(c["got"]) == c["code"]:
                        err = c["fn"]()
                        self.flash(err[:16] if isinstance(err, str) and err else c["done"], now)
                    else:
                        self.flash("Wrong code", now)
                    self.level, self.sel = c["back"]
        elif lv == "confirm":
            if ev in ("cw", "ccw"):
                self.sel = 1 - self.sel
            elif ev == "click":
                msg, fn, done, home, back = self.confirm
                if self.sel == 1:
                    res = fn()
                    self.flash(res[:16] if isinstance(res, str) and res else done, now)
                if self.sel == 1 and home:
                    self.level = "home"; self.page = 0
                else:
                    self.level, self.sel = back

    def profile_items(self):
        a = self.app
        items = [("*" if i == a.prof.index() else " ") + nm for i, nm in enumerate(a.prof.names())]
        if a.prof.count() < G.MAX_PROFILES:
            items.append("+ Add profile")
        items.append("< Back")
        return items

    def ask_code(self, what, fn, done="Restarting...", back=("reset", 0)):
        """Resets need a 3-digit code shown on screen, dialled in digit by digit, so a stray press or a curious
        visitor can't trigger one. The code is new every time."""
        import os
        b = os.urandom(2)
        code = "%03d" % (((b[0] << 8) | b[1]) % 900 + 100)
        self.code = {"what": what, "fn": fn, "code": code, "got": [], "digit": 0, "done": done, "back": back}
        self.level = "code"

    def ask(self, msg, fn, done, home=False):
        """Yes/No screen, cursor starts on No. A stray extra press can't trigger the action."""
        self.confirm = (msg, fn, done, home, (self.level, self.sel))
        self.level = "confirm"; self.sel = 0

    def choose(self, now):
        a = self.app
        if self.level == "menu":
            item = MAIN_MENU[self.sel]
            if item.startswith("Start"):
                self.ask("Start generator?", lambda: a.ctl.cmd("start"), "Start requested", home=True)
            elif item.startswith("Stop"):
                self.ask("Stop generator?", lambda: a.ctl.cmd("stop"), "Stop requested", home=True)
            elif item.startswith("Exercise"):
                self.ask("Exercise now?", lambda: a.ctl.cmd("exercise"), "Exercise start", home=True)
            elif item.startswith("Clear"):
                a.ctl.cmd("clear"); self.flash("Fault cleared", now); self.level = "home"
            elif item == "Settings":
                self.level = "settings"; self.sel = 0; self.top = 0
            elif item.startswith("Gen profile"):
                self.level = "profiles"; self.sel = a.prof.index(); self.top = 0
            elif item.startswith("Radio"):
                self.level = "radio"; self.sel = 0; self.top = 0
            elif item.startswith("Reset"):
                self.level = "reset"; self.sel = 0; self.top = 0
            else:
                self.level = "home"
        elif self.level == "reset":
            item = RESET_MENU[self.sel]
            if item == "Reset stats":
                self.ask("Reset stats?", a.reset_stats, "Stats reset")
            elif item == "Reset settings":
                self.ask_code("Reset settings", lambda: a.factory_reset(False), back=("reset", self.sel))
            elif item == "Factory reset":
                self.ask_code("Erase all data", lambda: a.factory_reset(True), back=("reset", self.sel))
            else:
                self.level = "menu"; self.sel = 7
        elif self.level == "radio":
            item = RADIO_MENU[self.sel]
            if item.startswith("Learn"):
                nm = "START" if "START" in item else "STOP"
                a.pending = ("learn", nm)
                self.flash("Hold fob %s..." % ("2x" if nm == "START" else "OFF"), now)
            elif item == "Clone remote":
                self.flash(a.radio.use_clone()[:16], now)
            elif item == "New remote ID":
                self.flash(a.radio.use_new_id()[:16], now)
            elif item.startswith("Pair"):
                self.level = "pair"
            elif item.startswith("Send"):
                nm = "START" if "START" in item else "STOP"
                ok = a.radio.press(nm, a.cfg["press_ms"])
                self.flash(("Sent " + nm) if ok else "No radio code", now)
            elif item == "Codes, no fob":
                fn = lambda: "only when IDLE" if a.profile_busy() else a.radio.make_no_fob()
                if a.radio.ready():      # would replace working codes: same protection as Erase
                    self.ask_code("Replace codes", fn, "Codes made-pair", ("radio", self.sel))
                else:
                    self.ask("Make new codes?", fn, "Codes made-pair")
            elif item.startswith("Erase"):
                self.ask_code("Erase codes", lambda: "only when IDLE" if a.profile_busy() else a.radio.erase(),
                              "Codes erased", ("radio", self.sel))
            else:
                self.level = "menu"; self.sel = 6
        elif self.level == "profiles":
            n = a.prof.count()
            items = self.profile_items()
            if self.sel < n:
                i = self.sel
                name = a.prof.names()[i]
                if i == a.prof.index():
                    self.flash("Already in use", now)
                elif a.profile_busy():
                    self.flash("Only when IDLE", now)
                else:
                    self.ask(("Use %s?" % name)[:16], lambda: a.select_profile(i), "Using " + name)
            elif items[self.sel].startswith("+"):
                if a.profile_busy():
                    self.flash("Only when IDLE", now)
                else:
                    self.ask("Add profile?", lambda: a.add_profile("Generator %d" % (n + 1)),
                             "Added - learn it")
            else:
                self.level = "menu"; self.sel = 5
        elif self.level == "settings":
            if self.sel == len(G.SPEC):
                if self.dirty_cfg:
                    a.save_config(); self.dirty_cfg = False; self.flash("Settings saved", now)
                self.level = "menu"; self.sel = 4
            else:
                self.level = "edit"

    # ---------------------------------------------------------------- drawing
    def title(self, d, s, right=""):
        d.fill_rect(0, 0, 128, 9, 1)
        d.text(s[:16], 1, 1, 0)
        if right:
            d.text(right, 128 - 8 * len(right) - 1, 1, 0)

    def rf_short(self):
        r = self.app.radio
        if not r.ok():
            return "RF: no CC1101"
        m = {"CLONE": "clone", "NEWID": "own ID"}.get(r.db.get("mode"), "")
        return ("RF %s ready" % m) if r.ready() else "RF: no codes"

    def line(self, d, row, s, inv=False):
        y = 10 + row * 9
        if inv:
            d.fill_rect(0, y - 1, 128, 9, 1)
        d.text(s[:16], 0, y, 0 if inv else 1)

    def draw(self, d, now):
        a = self.app
        c = a.ctl
        d.fill(0)
        if self.level == "home":
            pg = PAGES[self.page]
            blink = int(now * 2) % 2
            self.title(d, pg, "%d/%d" % (self.page + 1, len(PAGES)))
            if pg == "STATUS":
                stn = G.STATE_NAMES[c.state]
                if c.state in (G.START_PRESS, G.START_WAIT):
                    stn = "TRY %d/%d" % (c.attempts, a.cfg["start_tries"])
                self.line(d, 0, "%-6s%10s" % (a.cfg["mode"], stn), inv=(c.state == G.FAULT and blink))
                self.line(d, 1, "Gen:%-4s Req:%s" % ("ON" if c.running() else "OFF", "YES" if c.request() else ("..." if c.request_raw else "no")))
                self.line(d, 2, "Batt %4.1fV" % a.vbat)
                ac = "AC %2dHz" % int(a.inp.ac_hz) if a.inp.ac_present() else "AC --"
                self.line(d, 3, ac)
                if c.state in (G.RUNNING, G.EXT_RUN, G.STOP_PRESS, G.STOP_WAIT):
                    self.line(d, 4, "Run %s" % hms(c.run_time(now)))
                elif c.state == G.RETRY_WAIT:
                    left = max(0, a.cfg["retry_wait_s"] - (now - c.t_state))
                    self.line(d, 4, "Try %d/%d in %s" % (c.attempts + 1, a.cfg["start_tries"], hms(left)))
                elif c.state == G.FAULT:
                    self.line(d, 4, "Stopped trying" if c.fault_kind == "start" else "Check generator")
                else:
                    ex = c.exercise_left(now)
                    self.line(d, 4, "Exer in %s" % hms(ex) if ex is not None else "Exercise off")
                msg = c.fault_msg if c.state == G.FAULT else c.msg
                if len(msg) > 16 and int(now / 3) % 2:
                    msg = msg[16:]
                self.line(d, 5, msg[:16])
            elif pg == "STATS":
                s = a.stats
                self.line(d, 0, "Starts ok %5d" % s["starts_ok"])
                self.line(d, 1, "Start fail %4d" % s["starts_fail"])
                self.line(d, 2, "Exercises %5d" % s["exercises"])
                self.line(d, 3, "Selfstop%2d Flt%2d" % (s["unexpected"] % 100, s["faults"] % 100))
                self.line(d, 4, "Run hrs %7.1f" % (s["run_s"] / 3600))
                self.line(d, 5, "Last run %s" % hms(s["last_run_s"]))
            elif pg == "LOG":
                ev = a.events[-6:][::-1]
                for i, (t, m) in enumerate(ev):
                    # 12 characters fit after the age: longer messages show in turns, 2.5 s per part
                    parts = [m[k:k + 12] for k in range(0, len(m), 12)] or [""]
                    part = parts[int(now / 2.5) % len(parts)]
                    self.line(d, i, ("%-4s" % ago(now - t)) + part)
                if not ev:
                    self.line(d, 0, "(no events)")
            elif pg == "INFO":
                self.line(d, 0, "v%s up %s" % (G.VERSION, hms(now)))
                self.line(d, 1, ("IP " + a.web.ip) if a.web.ip else ("Wi-Fi " + a.web.mode))
                self.line(d, 2, a.prof.cur()["name"])
                self.line(d, 3, "Detect %s" % a.cfg["detect"])
                self.line(d, 4, "Dry:%s B%4.1fV" % ("CLOSED" if a.inp_dry else "open", a.vbat))
                self.line(d, 5, self.rf_short())
        elif self.level in ("menu", "radio"):
            items = {"menu": MAIN_MENU, "radio": RADIO_MENU}[self.level]
            self.title(d, "MENU" if self.level == "menu" else ("RF " + a.prof.cur()["name"])[:16])
            self._list(d, items)
        elif self.level == "code":
            c = self.code
            self.title(d, c["what"].upper()[:16])
            self.line(d, 0, "To confirm, dial")
            self.line(d, 1, "this code: " + c["code"])
            self.line(d, 3, "  Code: " + "".join(c["got"]) + "[%d]" % c["digit"])
            self.line(d, 4, "Turn = digit")
            self.line(d, 5, "Press=OK BACK=no")
        elif self.level == "reset":
            self.title(d, "RESET")
            self._list(d, RESET_MENU)
        elif self.level == "profiles":
            self.title(d, "GENERATOR", "%d/%d" % (a.prof.count(), G.MAX_PROFILES))
            self._list(d, self.profile_items())
        elif self.level == "pair":
            self.title(d, "PAIR TO GEN")
            if a.cfg.get("pair_sig") == "ON+OFF":       # WEN: pairing button, then ON+OFF within 5 s
                self.line(d, 0, "1 Battery sw ON")
                self.line(d, 1, "2 Press gen PAIR")
                self.line(d, 2, "  once (red)")
                self.line(d, 3, "3 Click knob <5s")
                self.line(d, 4, "  (sends ON+OFF)")
            else:                                     # Predator: hold Start/Stop 10 s, then START
                self.line(d, 0, "1 Gen switch ON")
                self.line(d, 1, "2 Hold gen START")
                self.line(d, 2, "  10s, green LED")
                self.line(d, 3, "3 Click knob")
                self.line(d, 4, "  (sends START)")
            self.line(d, 5, self.rf_short())
        elif self.level in ("settings", "edit"):
            self.title(d, "SETTINGS", "%d/%d" % (min(self.sel + 1, len(G.SPEC)), len(G.SPEC)))
            items = []
            for k, *_rest in G.SPEC:
                label = G.SPEC_BY_KEY[k][6]
                items.append(label)
            items.append("< Save & back")
            self._list(d, items, values=True)
            if self.level == "edit":
                key = G.SPEC[self.sel][0]
                d.fill_rect(8, 30, 112, 22, 0)
                d.rect(8, 30, 112, 22, 1)
                lab = G.SPEC_BY_KEY[key][6]
                d.text(lab[:13], 12, 33, 1)
                v = "< " + G.fmt_setting(a.cfg, key) + " >"
                d.text(v, 64 - 4 * len(v), 42, 1)
        elif self.level == "confirm":
            self.title(d, "CONFIRM")
            for i, part in enumerate(self.confirm[0].split("\n")[:2]):
                self.line(d, 1 + i, part)
            self.line(d, 3, "  No", inv=self.sel == 0)
            self.line(d, 4, "  Yes", inv=self.sel == 1)
        if self.flash_msg and now - self.flash_t < 2.0:
            d.fill_rect(0, 54, 128, 10, 1)
            d.text(self.flash_msg[:16], 0, 55, 0)

    def _list(self, d, items, values=False):
        rows = 6
        if self.sel < self.top:
            self.top = self.sel
        if self.sel >= self.top + rows:
            self.top = self.sel - rows + 1
        for r in range(rows):
            i = self.top + r
            if i >= len(items):
                break
            s = items[i]
            if values and i < len(G.SPEC):
                v = G.fmt_setting(self.app.cfg, G.SPEC[i][0])
                s = (s[:15 - len(v)] + " " * 16)[:15 - len(v)] + " " + v
            self.line(d, r, s, inv=(i == self.sel))
