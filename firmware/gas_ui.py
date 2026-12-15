# gas_ui.py - the front panel: 128x64 OLED (16 characters x 7 lines), knob (turn / press / hold) and BACK button.
# Turn on the home screen to flip Status / History / About; press for the menu. Every screen is one entry on a stack:
# press goes in, BACK (or holding the knob) comes back out. The same choices as the web page, worded the same way.
import framebuf
import gas_core as G


def hms(s):
    s = int(max(0, s))
    if s >= 3600:
        return "%dh%02dm" % (s // 3600, (s % 3600) // 60)
    if s >= 60:
        return "%dm%02ds" % (s // 60, s % 60)
    return "%ds" % s


def ago(s):
    s = int(s)
    if s < 120:
        return "%ds" % s
    if s < 7200:
        return "%dm" % (s // 60)
    if s < 172800:
        return "%dh" % (s // 3600)
    return "%dd" % (s // 86400)


def fit(a, b=""):
    """a on the left, b on the right, 16 characters in all."""
    b = str(b)
    n = 16 - len(b) - (1 if b else 0)
    a = str(a)[:n]
    return a + " " * (n - len(a)) + (" " + b if b else "")


def wrap(t, n=16):
    out, line = [], ""
    for w in str(t).split(" "):
        if len(line) + len(w) + (1 if line else 0) > n:
            out.append(line)
            line = w[:n]
        else:
            line = (line + " " + w) if line else w
    if line:
        out.append(line)
    return out


# Settings as shown on the panel: (key, label, zero text, hint for the edit screen). Same groups as the web page.
SETTING_GROUPS = (
    ("Running auto", (("req_on_s", "Start delay", None, "Inverter asking"), ("req_off_s", "Stop delay", None, "Inverter done"),
                      ("min_run_m", "Min run", None, "Once started"), ("max_run_m", "Max run", "Off", "Longest run"))),
    ("Start/stop chk", (("run_conf_s", "On confirm", None, "Power on this long"), ("off_conf_s", "Off confirm", None, "Power off this long"),
                        ("tries", "Tries", None, "Start and stop"), ("retry_wait_s", "Rest", None, "Between start tries"))),
    ("Exercise runs", (("ex_en", "Exercise", None, "Only in Auto"), ("ex_int_m", "Every", None, ""), ("ex_run_m", "Run for", None, ""),
                       ("ex_boot_m", "After boot", "Off", "After a restart"))),
    ("This box", (("dry_active", "Inverter", None, "Contact that means start"), ("detect", "AC leads", None, "None = assume it started"),
                  ("vbat_cal", "Batt adj", None, "1.000 = no change"), ("disp_off_m", "Screen off", "Never", ""),
                  ("enc_rev", "Knob rev", None, "Swap knob direction"), ("oled_flip", "Flip screen", None, "On for this lid"),
                  ("web_en", "Wi-Fi", None, "Off: panel only"))),
    ("Sound", (("beep_start", "Start beep", None, "Before each start"), ("beep_alarm", "Alarm", None, "When it needs help"))),
)
GEN_SETTINGS = (("start_press", "Start press", "Presses to start"), ("start_ms", "Start hold", "Each Start press"),
                ("stop_press", "Stop press", "Presses to stop"), ("stop_ms", "Stop hold", "Each Stop press"),
                ("gap_ms", "Press gap", "Between presses"), ("start_wait_s", "Start wait", "Longest to start"),
                ("stop_wait_s", "Stop wait", "Longest to stop"))
CHOICE_TEXT = {"AUTO": "Auto", "MANUAL": "Manual", "AC": "Conn", "BLIND": "None", "CLOSED": "Closed", "OPEN": "Open"}
BIG = {G.IDLE: "OFF", G.START_PRESS: "STARTING", G.START_WAIT: "STARTING", G.RETRY_WAIT: "STARTING",
       G.RUNNING: "RUNNING", G.EXT_RUN: "RUNNING", G.STOP_PRESS: "STOPPING", G.STOP_WAIT: "STOPPING", G.FAULT: "ALARM"}
HOME_PAGES = 3                  # Status, History, About


def fmt(cfg, key, zero=None):
    v = cfg[key]
    spec = G.SPEC_BY_KEY[key]
    if spec[2] is None:
        return CHOICE_TEXT.get(v, str(v))
    if zero and v == 0:
        return zero
    if spec[5] == "bool":
        return "On" if v else "Off"
    if key == "enc_rev":
        return "Rev" if v else "Normal"
    return G.fmt_setting(cfg, key)


class UI:
    def __init__(self, app):
        self.app = app
        self.st = [{"k": "home", "p": 0}]
        self.flash_msg = None
        self.flash_t = 0
        self.wz = None              # panel setup steps (the learning itself is app.setup)
        self.t_wz = 0

    def flash(self, msg, now):
        self.flash_msg = msg
        self.flash_t = now

    # ---------------------------------------------------------------- screen stack
    def top(self):
        return self.st[-1]

    def push(self, scr):
        scr.setdefault("sel", 0)
        scr.setdefault("top", 0)
        self.st.append(scr)

    def pop(self):
        if len(self.st) > 1:
            self.st.pop()

    def home(self):
        self.st = [self.st[0]]

    def idle(self):
        return not self.app.profile_busy()

    # ---------------------------------------------------------------- lists: (label, action, value)
    def items(self, scr, now):
        a = self.app
        c = a.ctl
        k = scr["id"]
        it = []
        if k == "menu":
            if c.state in (G.START_PRESS, G.START_WAIT, G.RETRY_WAIT, G.RUNNING, G.EXT_RUN, G.STOP_PRESS, G.STOP_WAIT):
                it.append(("Stop generator", lambda: self.ask("Stop the", "generator?", lambda: self.cmd("stop", "Stopping"))))
            elif a.prof.cur():
                it.append(("Start generator", lambda: self.ask("Start the", "generator?", lambda: self.cmd("start", "Starting", True))))
            if c.state == G.FAULT:
                it.append(("Clear alarm", lambda: self.cmd("clear", "Cleared")))
            if a.prof.cur() and c.state == G.IDLE and a.cfg["mode"] == "AUTO" and a.cfg["ex_en"]:
                it.append(("Exercise now", lambda: self.ask("Start an", "exercise run?", lambda: self.cmd("exercise", "Exercise run", True))))
            it.append(("Mode", lambda: self.push({"k": "list", "id": "mode", "sel": 0 if a.cfg["mode"] == "AUTO" else 1}),
                       "Auto" if a.cfg["mode"] == "AUTO" else "Man"))
            it.append(("Generators", lambda: self.push({"k": "list", "id": "gens"})))
            it.append(("Settings", lambda: self.push({"k": "list", "id": "set"})))
            it.append(("History", lambda: self.push({"k": "log"})))
            it.append(("Reset...", lambda: self.push({"k": "list", "id": "reset"})))
            it.append(("About", lambda: self.push({"k": "about"})))
        elif k == "mode":
            for m, lab in (("AUTO", "Automatic"), ("MANUAL", "Manual")):
                it.append((("*" if a.cfg["mode"] == m else " ") + lab, (lambda m=m: self.set_mode(m, now))))
        elif k == "gens":
            for i, n in enumerate(a.prof.names()):
                it.append((("*" if i == a.prof.index() else " ") + n, (lambda i=i: self.push({"k": "list", "id": "gen", "i": i}))))
            if a.prof.count() < G.MAX_PROFILES:
                it.append(("+ Add generator", lambda: self.wz_begin(None, now)))
        elif k == "gen":
            i = scr["i"]
            if not (0 <= i < a.prof.count()):
                return [("< Back", self.pop)]
            p = a.prof.d["list"][i]
            act = i == a.prof.index()
            own = p["rf"].get("mode") == "NEWID"
            if not act:
                it.append(("Use this", lambda: self.use_gen(i, now)))
            else:
                it.append(("Send Start", lambda: self.cmd("test_start", "Start sent")))
                it.append(("Send Stop", lambda: self.cmd("test_stop", "Stop sent")))
            it.append(("Connect again" if own else "Teach remote", lambda: self.wz_begin(i, now, "pair" if own else "teach")))
            if p["make"] in ("pred", "wen"):
                it.append(("Teach remote" if own else "New remote ID", lambda: self.wz_begin(i, now, "teach" if own else "newid")))
            it.append(("Timing...", lambda: self.push({"k": "list", "id": "gt", "i": i})))
            if not act:
                it.append(("Delete", lambda: self.code("Delete gen", lambda: self.del_gen(i, now))))
        elif k == "gt":
            i = scr["i"]
            p = a.prof.d["list"][i]
            full = dict(a.cfg)
            full.update(p["cfg"])
            for key, lab, hint in GEN_SETTINGS:
                it.append((lab, (lambda key=key, lab=lab, hint=hint: self.edit_gen(i, key, lab, hint, now)), fmt(full, key)))
        elif k == "set":
            for j, (name, _f) in enumerate(SETTING_GROUPS):
                it.append((name, (lambda j=j: self.push({"k": "list", "id": "sg", "j": j}))))
        elif k == "sg":
            for key, lab, zero, hint in SETTING_GROUPS[scr["j"]][1]:
                it.append((lab, (lambda key=key, lab=lab, zero=zero, hint=hint: self.push(
                    {"k": "edit", "key": key, "lab": lab, "zero": zero, "hint": hint, "v": a.cfg[key]})), fmt(a.cfg, key, zero)))
        elif k == "reset":
            it.append(("Clear history", lambda: self.ask("Clear the", "history?", lambda: self.clear_hist(now))))
            it.append(("Reset settings", lambda: self.code("Reset settings", lambda: a.factory_reset(False))))
            it.append(("Factory reset", lambda: self.code("Erase all", lambda: a.factory_reset(True))))
        it.append(("< Back", self.pop))
        return it

    # ---------------------------------------------------------------- actions
    def cmd(self, name, msg, needs_gen=False):
        a = self.app
        if needs_gen and not a.ctl.ready:
            self.flash("No codes yet", a.clock.now())
            return
        a.ctl.cmd(name)
        if name != "clear":                 # the controller itself logs "Alarm cleared"
            a.log("Box: " + {"start": "Start pressed", "stop": "Stop pressed", "exercise": "Exercise now pressed",
                             "test_start": "Send Start pressed", "test_stop": "Send Stop pressed"}.get(name, name))
        self.home()
        self.flash(msg, a.clock.now())

    def set_mode(self, m, now):
        a = self.app
        a.cfg["mode"] = m
        a.save_config()
        self.pop()
        self.flash("Automatic" if m == "AUTO" else "Manual", now)

    def use_gen(self, i, now):
        if not self.idle():
            return self.flash("Stop it first", now)
        name = self.app.prof.names()[i]
        self.ask("Use", name[:15] + "?", lambda: self.app.select_profile(i) or self.flash("Using " + name, now))

    def del_gen(self, i, now):
        e = self.app.delete_profile(i)
        if e:
            return e
        self.pop()
        return None

    def clear_hist(self, now):
        a = self.app
        a.reset_stats()
        del a.events[:]
        self.flash("History cleared", now)

    def edit_gen(self, i, key, lab, hint, now):
        a = self.app
        if i == a.prof.index() and a.profile_busy():
            return self.flash("Stop it first", now)
        p = a.prof.d["list"][i]
        self.push({"k": "edit", "key": key, "lab": lab, "zero": None, "hint": hint, "v": p["cfg"][key], "gi": i})

    def ask(self, l1, l2, yes):
        self.push({"k": "ask", "l1": l1, "l2": l2, "yes": yes})

    def code(self, label, fn):
        import os
        n = 100 + int.from_bytes(os.urandom(2), "big") % 900
        self.push({"k": "code", "lab": label, "c": str(n), "got": "", "d": 0, "fn": fn})

    # ---------------------------------------------------------------- add / teach / connect (same steps as the web)
    def wz_begin(self, gi, now, step=None):
        a = self.app
        if not self.idle():
            return self.flash("Stop it first", now)
        if gi is None:
            self.wz = {"step": "make", "gi": None}
        else:
            e = a.setup_begin(a.prof.d["list"][gi]["make"], gi)
            if e:
                return self.flash(e[:16], now)
            self.wz = {"step": step, "gi": gi, "make": a.prof.d["list"][gi]["make"]}
        self.push({"k": "wiz"})

    def wz_go(self, step, wait=0, after=None):
        self.wz["step"] = step
        self.top()["sel"] = 0
        self.t_wz = self.app.clock.now() + wait if wait else 0
        self.wz["after"] = after

    def wz_end(self, msg):
        self.wz = None
        self.pop()
        self.flash(msg, self.app.clock.now())

    def wz_cancel(self):
        self.app.setup_cancel()
        self.wz_end("Cancelled")

    def wz_finish(self, use=True):
        a = self.app
        gi = self.wz["gi"]
        name = "" if gi is not None else a.prof.auto_name(self.wz["make"])
        e = a.setup_finish(name, use)
        self.wz_end(e[:16] if e else ("Remote updated" if gi is not None else "Added " + name))

    def wz_def(self):
        """(title, lines, options). Options are (label, action)."""
        a = self.app
        w = self.wz
        m = w.get("make")
        s = w["step"]
        st = a.setup_state() or {}
        if s == "make":
            def pick(mk):
                e = a.setup_begin(mk)
                if e:
                    return self.wz_end(e[:16])
                w["make"] = mk
                self.wz_go("teach")
            return ("ADD GENERATOR", ["Which make?"], [("Predator 5000", lambda: pick("pred")), ("WEN DF452iX", lambda: pick("wen")),
                                                      ("Other", lambda: pick("custom")), ("Cancel", self.wz_cancel)])
        if s == "teach":
            done = lambda n, v: n >= 2 and v == "fixed"
            sdone, pdone = done(st.get("start", 0), st.get("start_v")), done(st.get("stop", 0), st.get("stop_v"))
            if st.get("listening") or a.pending:
                return ("TEACH REMOTE", ["Listening...", "", "Press and hold", "your %s button" % ("Stop" if sdone else "Start")], [])
            cnt = lambda ok, n: "ok" if ok else "%d of 2" % min(2, n)
            lines = ["Hold remote near", "Start: " + cnt(sdone, st.get("start", 0)), "Stop:  " + cnt(pdone, st.get("stop", 0))]
            if "rolling" in (st.get("start_v"), st.get("stop_v")):
                lines = ["Remote changes", "its code: can't", "be copied."]
            if sdone and pdone:
                def use_codes():
                    msg = a.setup_use_codes()
                    if not msg.startswith("cloned"):
                        return self.flash(msg[:16], a.clock.now())
                    self.wz_go("how" if m == "custom" else "test")
                return ("TEACH REMOTE", lines, [("Next", use_codes), ("Cancel", self.wz_cancel)])
            nm = "STOP" if sdone else "START"
            o = [("Listen " + G.cap(nm), lambda: a.setup_learn(nm))]
            if m in ("pred", "wen") and st.get("start", 0) == 0:
                o.append(("No remote?", lambda: self.wz_go("newid")))
            return ("TEACH REMOTE", lines, o + [("Cancel", self.wz_cancel)])
        if s == "newid":
            lines = ["Gen keeps only 1", "remote: your fob", "will stop working"] if m == "pred" else ["Gen may forget", "your handheld", "remote."]
            def mk_new():
                msg = a.setup_new_id()
                if not msg.startswith("codes"):
                    return self.flash(msg[:16], a.clock.now())
                self.wz_go("pair")
            return ("NEW REMOTE ID", lines, [("Make new ID", mk_new), ("Teach remote", lambda: self.wz_go("teach"))])
        if s == "pair":
            lines = ["Hold gen switch", "10 s until it", "flashes green."] if m == "pred" else ["Press the pair", "button on the", "generator."]
            def send():
                a.pair_send()
                self.wz_go("send", 2.5 if m == "pred" else 1.2, "didc")
            return ("CONNECT", lines, [("Connect", send), ("Cancel", self.wz_cancel)])
        if s == "send":
            return ("CONNECT", ["Connecting...", "", "Sending pairing", "signal"], [])
        if s == "didc":
            return ("CONNECT", ["Did it connect?"], [("Yes", lambda: self.wz_go("test")), ("No", lambda: self.wz_go("fail"))])
        if s == "fail":
            return ("CONNECT", ["No luck? Try", "again, or teach", "your remote."],
                    [("Try again", lambda: self.wz_go("pair")), ("Teach remote", lambda: self.wz_go("teach")), ("Cancel", self.wz_cancel)])
        if s in ("how", "howstop"):
            first = s == "how"
            def pick(v):
                if first:
                    w["sp"] = v
                    self.wz_go("howstop")
                else:
                    a.setup_presses(w["sp"], v)
                    self.wz_go("test")
            return ("START WITH" if first else "STOP WITH", ["How does the", "remote %s it?" % ("start" if first else "stop")],
                    [("One press", lambda: pick("one")), ("Two presses", lambda: pick("two")), ("Press and hold", lambda: pick("hold"))])
        if s == "test":
            def go():
                a.setup_test("START")
                cf = (a.setup or {}).get("cfg", a.cfg)
                self.wz_go("testing", (cf["start_press"] * cf["start_ms"] + (cf["start_press"] - 1) * cf["gap_ms"]) / 1000 + 3, "didstart")
            skip = (lambda: self.wz_finish()) if w["gi"] is not None else (lambda: self.wz_go("done"))
            return ("TEST", ["Start it now", "to test?"], [("Start", go), ("Skip test", skip), ("Cancel", self.wz_cancel)])
        if s == "testing":
            return ("TEST", ["Sending Start", "", "Listen for the", "engine."], [])
        if s == "didstart":
            def yes():
                if a.cfg["detect"] != "BLIND" and not a.inp.ac_present():
                    return self.wz_go("noac")
                a.setup_test("STOP")
                self.wz_go("stopping", 2.5, "fin")
            return ("TEST", ["Did it start?"], [("Yes", yes), ("No", lambda: self.wz_go("nostart"))])
        if s == "noac":
            def blind():
                a.cfg["detect"] = "BLIND"
                a.save_config()
                a.setup_test("STOP")
                self.wz_go("stopping", 2.5, "fin")
            return ("NO POWER SEEN", ["It started, but", "no power was", "sensed. Check", "AC sense leads."],
                    [("Test again", lambda: self.wz_go("test")), ("No AC sense", blind)])
        if s == "nostart":
            o = []
            cf = (a.setup or {}).get("cfg", {})
            if m == "custom" and cf.get("start_ms", 500) < 2000:
                two = cf.get("start_press", 1) == 2
                o.append(("Try 1 press" if two else "Try 2 presses",
                          lambda: (a.setup_presses("one" if two else "two", w.get("pp", "one")), self.wz_go("test"))))
            return ("TEST", ["Didn't start.", "Check fuel and", "its switch."], o + [("Try again", lambda: self.wz_go("test")),
                                                                                    ("Cancel", self.wz_cancel)])
        if s == "stopping":
            return ("TEST", ["Stopping it..."], [])
        if s == "done":
            return ("DONE", ["Add", a.prof.auto_name(m), "Use it now?"], [("Yes", lambda: self.wz_finish(True)),
                                                                         ("No", lambda: self.wz_finish(False))])
        return ("", [], [("Cancel", self.wz_cancel)])

    def wz_tick(self, now):
        w = self.wz
        if w and self.t_wz and now >= self.t_wz:
            self.t_wz = 0
            nxt = w.get("after")
            if nxt == "fin":
                if w["gi"] is not None:
                    self.wz_finish()
                else:
                    self.wz_go("done")
            elif nxt:
                self.wz_go(nxt)

    # ---------------------------------------------------------------- input
    def event(self, ev, now):
        a = self.app
        t = self.top()
        k = t["k"]
        if ev == "back":
            if k == "home":
                if a.ctl.alarm:
                    self.flash("Alarm silenced", now)
                a.ctl.cmd("ack")
            elif k == "wiz":
                self.wz_cancel()
            elif k == "code":
                self.pop()
                self.flash("Cancelled", now)
            else:
                self.pop()
            return
        d = 1 if ev == "cw" else (-1 if ev == "ccw" else 0)
        if k == "home":
            if d:
                t["p"] = (t["p"] + d) % HOME_PAGES
            elif ev == "click":
                if a.ctl.alarm:
                    a.ctl.cmd("ack")
                self.push({"k": "list", "id": "menu"})
        elif k == "list":
            it = self.items(t, now)
            if d:
                t["sel"] = max(0, min(len(it) - 1, t["sel"] + d))
            elif ev == "click":
                it[min(t["sel"], len(it) - 1)][1]()
        elif k == "edit":
            if d:
                tmp = {t["key"]: t["v"]}
                G.adjust(tmp, t["key"], d)
                t["v"] = tmp[t["key"]]
            elif ev == "click":
                if "gi" in t:
                    gi = t["gi"]
                    if gi == a.prof.index() and a.profile_busy():
                        return self.flash("Stop it first", now)
                    p = a.prof.d["list"][gi]
                    p["cfg"][t["key"]] = t["v"]
                    if gi == a.prof.index():
                        a.prof.apply(a.cfg)
                else:
                    a.cfg[t["key"]] = t["v"]
                a.save_config()
                a.log("Box: %s set to %s" % (t["lab"], self.edit_text(t)))
                self.pop()
                self.flash("Saved", now)
        elif k == "ask":
            if d:
                t["sel"] = 1 if d > 0 else 0
            elif ev == "click":
                self.pop()
                if t["sel"]:
                    t["yes"]()
        elif k == "code":
            if d:
                t["d"] = (t["d"] + d) % 10
            elif ev == "click":
                t["got"] += str(t["d"])
                t["d"] = 0
                if len(t["got"]) == 3:
                    self.pop()
                    if t["got"] == t["c"]:
                        e = t["fn"]()
                        self.flash((e or "Done")[:16], now)
                    else:
                        self.flash("Wrong code", now)
        elif k == "log":
            if d:
                t["top"] = max(0, min(max(0, len(a.events) - 1), t["top"] + d))
            elif ev == "click":
                self.pop()
        elif k == "about":
            if ev == "click":
                self.pop()
        elif k == "wiz" and self.wz:
            title, lines, opts = self.wz_def()
            if d and opts:
                t["sel"] = max(0, min(len(opts) - 1, t["sel"] + d))
            elif ev == "click" and opts:
                opts[min(t["sel"], len(opts) - 1)][1]()

    def edit_text(self, t):
        tmp = dict(self.app.cfg)
        tmp[t["key"]] = t["v"]
        return fmt(tmp, t["key"], t.get("zero"))

    # ---------------------------------------------------------------- drawing
    def title(self, d, s, right=""):
        d.fill_rect(0, 0, 128, 9, 1)
        d.text(str(s)[:16 - (len(right) + 1 if right else 0)], 1, 1, 0)
        if right:
            d.text(right, 128 - 8 * len(right) - 1, 1, 0)

    def line(self, d, row, s, inv=False):
        y = 10 + row * 9
        if inv:
            d.fill_rect(0, y - 1, 128, 9, 1)
        d.text(str(s)[:16], 0, y, 0 if inv else 1)

    def big(self, d, s, y):
        """Text twice the normal size (16 x 16 per character, 8 across)."""
        s = s[:8]
        w = 8 * len(s)
        tmp = framebuf.FrameBuffer(bytearray(w), w, 8, framebuf.MONO_HLSB)
        tmp.fill(0)
        tmp.text(s, 0, 0, 1)
        x0 = (128 - 2 * w) // 2
        for yy in range(8):
            for xx in range(w):
                if tmp.pixel(xx, yy):
                    d.fill_rect(x0 + 2 * xx, y + 2 * yy, 2, 2, 1)

    def status_info(self, now):
        a = self.app
        c = a.ctl
        cfg = a.cfg
        if not a.prof.cur():
            return "Add one in Menu"
        st = c.state
        if st in (G.RUNNING, G.EXT_RUN):
            return "Run " + hms(c.run_time(now))
        if st in (G.START_PRESS, G.START_WAIT):
            return "Try %d/%d" % (c.attempts, cfg["tries"])
        if st == G.RETRY_WAIT:
            return "Retry in " + hms(cfg["retry_wait_s"] - (now - c.t_state))
        if st in (G.STOP_PRESS, G.STOP_WAIT):
            return "Stop try %d/%d" % (c.stop_attempts, cfg["tries"])
        if st == G.FAULT:
            return {"start": "Didn't start", "stop": "Didn't stop", "unexpected": "Stalled 3x"}.get(c.fault_kind, "Check generator")
        if cfg["mode"] == "MANUAL":
            return "Manual mode"
        ex = c.exercise_left(now)
        return ("Exer in " + hms(ex)) if ex is not None else "Exercise off"

    def draw(self, d, now):
        a = self.app
        c = a.ctl
        self.wz_tick(now)
        d.fill(0)
        t = self.top()
        k = t["k"]
        if k == "home" and t["p"] == 0:
            self.title(d, "STATUS", "AUTO" if a.cfg["mode"] == "AUTO" else "MAN")
            word = BIG.get(c.state, "OFF") if a.prof.cur() else "NO GEN"
            if word == "RUNNING" and a.cfg["detect"] == "BLIND":
                word = "STARTED"
            if not (c.state == G.FAULT and c.alarm and int(now * 2) % 2):
                self.big(d, word, 12)
            d.text(a.gen_name()[:16] if a.prof.cur() else "", 0, 30, 1)
            ac = "--" if a.cfg["detect"] == "BLIND" else ("%.1fHz" % a.inp.ac_hz if a.inp.ac_present() else "none")
            d.text(fit("AC " + ac, "%.1fV" % a.vbat), 0, 39, 1)
            d.text("Inv: asking" if c.request_raw else "Inv: not asking", 0, 48, 1)
            d.text(self.status_info(now)[:16], 0, 57, 1)
        elif k == "home" and t["p"] == 1:
            s = a.stats
            self.title(d, "HISTORY")
            d.text(fit("Starts %d" % s["starts_ok"], "Fail %d" % s["starts_fail"]), 0, 10, 1)
            d.text(fit("Hours %.1f" % (s["run_s"] / 3600), "Exer %d" % s["exercises"]), 0, 19, 1)
            d.fill_rect(0, 28, 128, 1, 1)
            ev = a.events[::-1][:2]             # the latest 2, each on up to 2 lines
            y = 30
            for tt, m in ev:
                for ln in wrap("%s %s" % (ago(now - tt), m))[:2]:
                    d.text(ln, 0, y, 1)
                    y += 9
            if not ev:
                d.text("No events yet", 0, 30, 1)
        elif k in ("about",) or (k == "home" and t["p"] == 2):
            self.title(d, "ABOUT")
            w = a.web
            for i, s in enumerate((a.cfg["name"], "Firmware " + G.VERSION, "Board Rev A",
                                   ("IP " + w.ip) if (a.cfg["web_en"] and w.ip) else ("Wi-Fi off" if not a.cfg["web_en"] else "Wi-Fi " + w.mode))):
                self.line(d, i, s)
            if not a.radio.ok():
                self.line(d, 5, "Radio not found")
        elif k == "list":
            it = self.items(t, now)
            names = {"menu": ("MENU", ""), "mode": ("MODE", ""), "gens": ("GENERATORS", "%d/%d" % (a.prof.count(), G.MAX_PROFILES)),
                     "set": ("SETTINGS", ""), "reset": ("RESET", ""), "gt": ("TIMING", "")}
            if t["id"] == "gen":
                i = t["i"]
                ttl = (a.prof.names()[i].upper() if 0 <= i < a.prof.count() else "GENERATOR", "*" if i == a.prof.index() else "")
            elif t["id"] == "sg":
                ttl = (SETTING_GROUPS[t["j"]][0].upper(), "")
            else:
                ttl = names.get(t["id"], ("", ""))
            self.title(d, ttl[0], ttl[1])
            t["sel"] = min(t["sel"], len(it) - 1)
            if t["sel"] < t["top"]:
                t["top"] = t["sel"]
            if t["sel"] > t["top"] + 5:
                t["top"] = t["sel"] - 5
            for r in range(6):
                i = t["top"] + r
                if i >= len(it):
                    break
                lab = it[i][0]
                val = it[i][2] if len(it[i]) > 2 else ""
                self.line(d, r, fit(lab, val), inv=(i == t["sel"]))
        elif k == "edit":
            self.title(d, t["lab"].upper())
            v = self.edit_text(t)
            self.big(d, v, 18)
            if t.get("hint"):
                d.text(t["hint"][:16], 0, 40, 1)
            d.text("Turn, then press", 0, 50, 1)
        elif k == "ask":
            self.title(d, "CONFIRM")
            d.text(t["l1"][:16], 0, 16, 1)
            d.text(t["l2"][:16], 0, 25, 1)
            for j, (lab, x) in enumerate((("No", 8), ("Yes", 72))):
                sel = t["sel"] == j
                if sel:
                    d.fill_rect(x, 44, 48, 10, 1)
                d.text(lab, x + 24 - 4 * len(lab), 45, 0 if sel else 1)
        elif k == "code":
            self.title(d, t["lab"].upper())
            d.text("Dial code " + t["c"], 0, 14, 1)
            d.text("to confirm:", 0, 23, 1)
            shown = t["got"] + str(t["d"]) + "_" * (2 - len(t["got"]))
            self.line(d, 3, "    " + "  ".join(shown))
            d.text("BACK cancels", 0, 56, 1)
        elif k == "log":
            ev = a.events[::-1]
            self.title(d, "HISTORY", ("%d/%d" % (min(t["top"] + 1, len(ev)), len(ev))) if ev else "")
            if not ev:
                self.line(d, 0, "No events yet")
            y = 11
            for tt, m in ev[t["top"]:t["top"] + 3]:
                for ln in wrap("%s ago %s" % (ago(now - tt), m))[:2]:
                    d.text(ln, 0, y, 1)
                    y += 9
        elif k == "wiz" and self.wz:
            ttl, lines, opts = self.wz_def()
            self.title(d, ttl)
            n = len(opts)
            for i, s in enumerate(lines[:6 - n]):
                d.text(s[:16], 0, 10 + i * 9, 1)
            t["sel"] = min(t["sel"], max(0, n - 1))
            for i, (lab, _f) in enumerate(opts):
                self.line(d, 6 - n + i, "> " + lab, inv=(i == t["sel"]))
        if self.flash_msg and now - self.flash_t < 2.0:
            d.fill_rect(0, 55, 128, 9, 1)
            m = self.flash_msg[:16]
            d.text(m, 64 - 4 * len(m), 56, 0)
