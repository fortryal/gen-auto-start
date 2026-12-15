# main.py - Gen Auto-Start Controller, firmware 1.1.0 for PCB Rev A (ESP32-S3-WROOM-1 + CC1101 module), MicroPython
import time
import json
import machine
import gc

# Start the Wi-Fi driver first, while the ESP32's internal RAM is still free. MicroPython's heap grows into internal
# RAM as the other modules load, and Wi-Fi started after that can fail with "WiFi Out of Memory".
try:
    import network
    network.WLAN(network.STA_IF).active(True)
except Exception as e:
    print("wifi pre-init", e)
gc.collect()

import gas_core as G
import gas_hw as H
import gas_ui as U

CFG_FILE = "config.json"
PROF_FILE = "profiles.json"
STATS_FILE = "stats.json"
LOG_FILE = "log.txt"
HIST_FILE = "history.json"   # the day charts, saved every 15 minutes so a restart doesn't wipe them


def load_json(fn, default):
    try:
        with open(fn) as f:
            return json.load(f)
    except Exception:
        return default


def save_json(fn, obj):
    try:
        with open(fn + ".tmp", "w") as f:
            json.dump(obj, f)
        import os
        try:
            os.remove(fn)
        except OSError:
            pass
        os.rename(fn + ".tmp", fn)
    except Exception as e:
        print("save fail", fn, e)


class Clock:
    def __init__(self):
        self.last = time.ticks_ms()
        self.ms = 0

    def now(self):
        t = time.ticks_ms()
        self.ms += time.ticks_diff(t, self.last)
        self.last = t
        return self.ms / 1000


RTC_TAG = b"GAS1"


def rtc_load():
    """Seconds-since-last-run saved before a soft or watchdog reset; None after a real power-up."""
    try:
        if machine.reset_cause() == machine.PWRON_RESET:
            return None
        d = machine.RTC().memory()
        if d and len(d) == 8 and bytes(d[:4]) == RTC_TAG:
            return int.from_bytes(bytes(d[4:]), "little")
    except Exception:
        pass
    return None


def rtc_save(secs):
    try:
        machine.RTC().memory(RTC_TAG + int(max(0, secs)).to_bytes(4, "little"))
    except Exception:
        pass


class App:
    def __init__(self):
        self.clock = Clock()
        self.out = H.Outputs()
        self.out.all_off()
        self.inp = H.Inputs()
        raw = load_json(CFG_FILE, {})
        self.cfg = G.sanitize_config(raw)
        self.stats = load_json(STATS_FILE, {})
        self.events = []
        hs = load_json(HIST_FILE, {})
        self.hist = {k: G.History(hs.get(k)) for k in ("hz", "vb", "rq")}   # web charts: AC Hz, battery V, inverter asking
        self.t_hist = 0
        now = self.clock.now()
        self.prof = G.Profiles(load_json(PROF_FILE, None), self.cfg)
        self.prof.apply(self.cfg)
        self.save_profiles()
        converted = isinstance(raw, dict) and ("buzzer" in raw or "press_ms" in raw or "pair_sig" in raw)
        if converted:
            save_json(CFG_FILE, self.cfg)         # first boot after an upgrade from 1.0.0: keep the converted file
        self.no_rf = {}                           # codes dict used while there is no generator
        self.radio = H.Radio(lambda fn, d: self.rf(), lambda fn, d: self.save_profiles())
        saved = rtc_load()
        self.ctl = G.Controller(self.cfg, self.press, log=self.log, stats=self.stats, now=now,
                                since_run=G.boot_since_run(self.cfg, saved))
        self.t_rtc = now
        self.enc = H.Encoder()
        self.sw = H.Button(H.PIN_ENC_SW)
        self.btn = H.Button(H.PIN_BTN)
        self.disp = H.Display(flip=self.cfg.get("oled_flip", 1))
        self.ui = U.UI(self)
        import gas_web
        self.web = gas_web.Web(self)
        self.web.start(now)
        self.vbat = 0.0
        self.inp_dry = False
        self.t_input = now
        self.t_stats = now
        self.t_draw = 0
        self.t_vbat = -10             # read the battery on the first pass, before the first chart point
        self.pending = None
        self.reboot_at = 0
        self.learn_msg = ""          # last learn result, shown on the web Radio page
        self.last_state = self.ctl.state
        self.beep_until = 0
        self.t_alarm_beep = 0
        self.setup = None
        self.sp = G.Presser(lambda n, st: self.radio.press(n, int(self.sp_ms(n))) if st else None)
        try:
            rc = machine.reset_cause()
            why = {getattr(machine, k, -1): w for k, w in (("PWRON_RESET", "power on"), ("HARD_RESET", "reset/crash"),
                   ("WDT_RESET", "watchdog"), ("SOFT_RESET", "soft reboot"), ("DEEPSLEEP_RESET", "deep sleep"))}.get(rc, str(rc))
        except Exception:
            why = "?"
        self.log("Box started: firmware %s (%s), %s" % (G.VERSION, why, self.gen_name()))
        if self.radio.ok():
            self.log(self.radio.info(), quiet=True)         # code details: log.txt only
        else:
            self.log("Radio module not found (RF: no CC1101)")
        if converted:
            self.log("Settings and generators converted from 1.0.0")
        ex = self.ctl.exercise_left(now)
        if ex is not None:
            self.log("Next exercise run in %s" % G.run_len(ex))
        if self.cfg["web_pin"] == G.DEFAULT_PIN:
            self.log("The PIN is still 1234: change it in Settings")

    # ---------------------------------------------------------------- generator helpers
    def rf(self):
        """The radio codes of the generator in use (a spare empty dict when there is no generator)."""
        p = self.prof.cur()
        return p["rf"] if p else self.no_rf

    def gen_name(self):
        p = self.prof.cur()
        return p["name"] if p else "no generator"

    def gen_make(self):
        p = self.prof.cur()
        return p["make"] if p else None

    # ---------------------------------------------------------------- radio "presses"
    def press(self, name, state):
        """Called by the controller's Presser for START/STOP presses (state True = pressed)."""
        if state:
            self.radio.press(name, self.cfg["stop_ms"] if name == "STOP" else self.cfg["start_ms"])

    # ---------------------------------------------------------------- persistence
    def log(self, msg, quiet=False):
        """quiet=True: only to Thonny and log.txt (technical lines), not to the History on the box and web page."""
        now = self.clock.now()
        if not quiet:
            self.events.append((now, msg))
            if len(self.events) > 40:
                self.events.pop(0)
        print("[%9.1f] %s" % (now, msg))
        try:
            with open(LOG_FILE, "a") as f:
                f.write("%d %s\n" % (int(now), msg))
            import os
            if os.stat(LOG_FILE)[6] > 16000:
                with open(LOG_FILE) as f:
                    lines = f.readlines()[-80:]
                with open(LOG_FILE, "w") as f:
                    f.write("--- boot-relative seconds, trimmed ---\n")
                    for ln in lines:
                        f.write(ln)
        except Exception:
            pass

    def save_profiles(self):
        save_json(PROF_FILE, self.prof.d)

    def profile_busy(self):
        """Profiles can only be changed while the controller is idle: switching codes mid-run could leave a
        running generator that the new profile can't stop."""
        return self.ctl.state not in (G.IDLE, G.FAULT)

    def select_profile(self, i):
        if self.profile_busy():
            return "only when IDLE"
        if i == self.prof.index():
            return None
        err = self.prof.select(i, self.cfg)
        if err:
            return err
        self.radio.db = self.rf()
        save_json(CFG_FILE, self.cfg)
        self.save_profiles()
        self.log("Now using %s" % self.gen_name())
        self.log(self.radio.info(), quiet=True)
        return None

    def add_profile(self, name, make="pred", use=True):
        """Add a generator of this make (codes empty; teach its remote next). Returns (error, index)."""
        if self.profile_busy():
            return "only when IDLE", -1
        err = self.prof.add(name, make, self.cfg, use)
        if err:
            return err, -1
        self.radio.db = self.rf()
        save_json(CFG_FILE, self.cfg)
        self.save_profiles()
        i = self.prof.count() - 1
        self.log("Generator added: %s (%s)" % (self.prof.names()[i], G.MAKES[self.prof.d["list"][i]["make"]]["label"]))
        return None, i

    # ---------------------------------------------------------------- guided setup (add / teach / connect)
    # While a setup runs, the radio works on the setup's own codes dict, so learning and test presses never touch
    # the generator in use. Only allowed while the controller is idle, so a running generator keeps its STOP code.
    def setup_begin(self, make, gi=None):
        if self.profile_busy():
            return "only when IDLE"
        if gi is not None and not (0 <= gi < self.prof.count()):
            return "no such generator"
        if make not in G.MAKES:
            make = "custom"
        cfg = dict(self.prof.d["list"][gi]["cfg"]) if gi is not None else dict(G.MAKES[make]["cfg"])
        self.setup = {"make": make, "gi": gi, "rf": {}, "cfg": cfg}
        self.radio.db = self.setup["rf"]
        self.learn_msg = ""
        self.log(("Teaching the remote again: %s" % self.prof.names()[gi]) if gi is not None else ("Adding a generator: %s" % G.MAKES[make]["label"]))
        return None

    def setup_state(self):
        s = getattr(self, "setup", None)
        if not s:
            return None
        L = s["rf"].get("learned", {})
        return {"make": s["make"], "gi": s["gi"], "start": len(L.get("START", [])), "stop": len(L.get("STOP", [])),
                "start_v": self.radio.verdict("START") if L.get("START") else "", "listening": bool(self.pending),
                "stop_v": self.radio.verdict("STOP") if L.get("STOP") else "", "msg": self.learn_msg,
                "codes": self.radio.ready(), "mode": s["rf"].get("mode", ""), "cfg": s["cfg"]}

    def setup_learn(self, name):
        if not getattr(self, "setup", None):
            return "no setup running"
        self.pending = ("learn", "START" if name == "START" else "STOP")
        self.learn_msg = "listening"
        return None

    def setup_use_codes(self):
        """After both buttons were heard twice: send exactly what the remote sends (clone)."""
        return self.radio.use_clone()

    def setup_new_id(self):
        """No remote: make a new remote ID from the make's known button values. It must then be paired."""
        return self.radio.make_no_fob(self.setup["make"])

    def setup_presses(self, start, stop):
        """Other generators: how the remote starts and stops it. 'one', 'two' or 'hold'."""
        c = self.setup["cfg"]
        for k, v in (("start", start), ("stop", stop)):
            c[k + "_press"] = 2 if v == "two" else 1
            c[k + "_ms"] = 3000 if v == "hold" else 500
        return None

    def sp_ms(self, name):
        c = self.setup["cfg"] if self.setup else self.cfg
        return c["stop_ms"] if name == "STOP" else c["start_ms"]

    def setup_test(self, name):
        """Press Start or Stop the way this generator needs (count and length from the setup's settings)."""
        c = self.setup["cfg"]
        k = "start" if name == "START" else "stop"
        if not self.radio.ready():
            return "no codes yet"
        ms = c[k + "_ms"]
        self.sp.press(name, c[k + "_press"], ms / 1000, c["gap_ms"] / 1000, self.clock.now())
        self.log("Test: sent %s" % G.cap(name))
        return None

    def setup_finish(self, name="", use=True):
        s = self.setup
        if s["gi"] is not None:                       # taught again / connected again
            p = self.prof.d["list"][s["gi"]]
            p["rf"].clear()
            p["rf"].update(s["rf"])
            if s["make"] == "custom":
                p["cfg"] = {k: s["cfg"][k] for k in G.PROFILE_KEYS}
                if s["gi"] == self.prof.index():
                    self.prof.apply(self.cfg)
            self.log("%s: remote updated" % p["name"])
        else:
            err, i = self.add_profile(name, s["make"], use)
            if err:
                return err
            p = self.prof.d["list"][i]
            p["rf"].update(s["rf"])
            p["cfg"] = {k: s["cfg"][k] for k in G.PROFILE_KEYS}
            if i == self.prof.index():
                self.prof.apply(self.cfg)
        self.setup = None
        self.radio.db = self.rf()
        save_json(CFG_FILE, self.cfg)
        self.save_profiles()
        return None

    def setup_cancel(self):
        if getattr(self, "setup", None):
            self.setup = None
            self.sp.abort()
            self.radio.db = self.rf()
            self.log("Adding or teaching cancelled")

    def pair_send(self):
        """Send the pairing signal for the setup's (or in-use) generator: Predator = hold START 2.5 s,
        WEN = ON and OFF pressed together (about 1 s)."""
        mk = G.MAKES.get((self.setup or {}).get("make") if getattr(self, "setup", None) else (self.gen_make() or "custom"),
                         G.MAKES["custom"])
        if mk["pair"] == "ON+OFF":
            ok = self.radio.press("BOTH", 1000)
            return "Sent ON+OFF" if ok else "No radio code"
        ok = self.radio.press("START", 2500)
        return "Sent START" if ok else "No radio code"

    def rename_profile(self, i, name):
        err = self.prof.rename(i, name)
        if not err:
            self.save_profiles()
        return err

    def delete_profile(self, i):
        name = self.prof.names()[i] if 0 <= i < self.prof.count() else "?"
        err = self.prof.delete(i, self.cfg)
        if not err:
            self.save_profiles()
            self.log("Generator deleted: %s" % name)
        return err

    def save_config(self):
        self.prof.store(self.cfg)
        self.save_profiles()
        save_json(CFG_FILE, self.cfg)
        self.disp.set_flip(self.cfg.get("oled_flip", 1))
        self.log("Settings saved")

    def save_stats(self):
        save_json(STATS_FILE, self.stats)

    def reset_stats(self):
        for k in list(self.stats):
            self.stats[k] = 0
        self.save_stats()
        self.log("History cleared")

    def factory_reset(self, everything=False):
        """everything=False: all shared settings (incl. Wi-Fi, passwords, PIN) back to factory values; the generator
        profiles, their codes and generator settings are kept. everything=True: also erase every profile and code,
        the stats and the log. Either way the controller restarts about 2 s later so the defaults take effect."""
        if self.profile_busy():
            return "only when IDLE"
        import os
        if everything:
            for fn in (PROF_FILE, STATS_FILE, LOG_FILE, CFG_FILE, HIST_FILE):
                try:
                    os.remove(fn)
                except OSError:
                    pass
            print("Factory reset: everything erased")
        else:
            cfg = G.default_config()
            self.prof.apply(cfg)               # keep the active generator profile's settings
            save_json(CFG_FILE, cfg)
            self.log("Settings reset to factory, restarting")
        self.reboot_at = self.clock.now() + 2
        return None

    def mem_check(self, now):
        """Keep MicroPython's heap from growing into the internal RAM the Wi-Fi driver needs, and record the lowest
        free internal RAM so a restart can be traced (shown on /api and logged every 10 min)."""
        gc.collect()
        try:
            import esp32
            # internal RAM only (the Wi-Fi driver's memory); the 8 MB PSRAM region shows as one large heap
            free = sum(h[1] for h in esp32.idf_heap_info(esp32.HEAP_DATA) if h[0] < 1000000)
        except Exception:
            return
        self.ram_free = free
        if free < getattr(self, "ram_min", 1 << 30):
            self.ram_min = free
        if now - getattr(self, "t_ram", -1e9) >= 600:
            self.t_ram = now
            self.log("RAM: internal free %d k (lowest %d k), heap free %d k" % (free // 1024, self.ram_min // 1024,
                                                                                gc.mem_free() // 1024), quiet=True)

    def backup(self):
        """Everything needed to rebuild this controller: settings (incl. Wi-Fi passwords and PIN), every generator
        profile with its remote codes and settings, and the stats."""
        self.prof.store(self.cfg)
        return {"type": "GenAutoStart backup", "version": G.VERSION, "config": self.cfg,
                "profiles": self.prof.d, "stats": self.stats}

    def restore(self, data):
        """Load a backup made by backup(): checked, written to flash, then a restart about 2 s later."""
        if self.profile_busy():
            return "only when IDLE"
        if not isinstance(data, dict) or data.get("type") != "GenAutoStart backup":
            return "not a GenAutoStart backup file"
        cfg = G.sanitize_config(data.get("config"))   # missing keys get defaults; a 1.0.0 backup is converted
        if not isinstance(data.get("profiles"), dict):
            return "backup has no generators"
        prof = G.Profiles(data.get("profiles"), cfg)
        prof.apply(cfg)
        stats = data.get("stats") if isinstance(data.get("stats"), dict) else self.stats
        save_json(PROF_FILE, prof.d)
        save_json(CFG_FILE, cfg)
        save_json(STATS_FILE, stats)
        self.log("Backup restored (%d %s), restarting" % (prof.count(), "generator" if prof.count() == 1 else "generators"))
        self.reboot_at = self.clock.now() + 2
        return None

    # ---------------------------------------------------------------- loop
    def running_raw(self, now):
        """Is the generator running? AC sense says so (BLIND mode is handled inside the controller)."""
        return self.inp.ac_present()

    def beep(self, now, dur, key="beep_start"):
        """key = the sound setting that allows this beep: beep_start (before a start) or beep_alarm."""
        if self.cfg[key]:
            self.beep_until = max(self.beep_until, now + dur)

    def do_pending(self, now, feed):
        p, self.pending = self.pending, None
        if p and p[0] == "learn":
            nm = p[1]
            pulses = self.radio.capture(1500, feed=feed)
            code = self.radio.learn(nm, pulses)
            v = self.radio.verdict(nm)
            b = G.cap(nm)
            if code is None:
                say = "%s: nothing heard" % b
            elif v == "need 2 presses":
                say = "%s: heard once, press it again" % b
            elif v == "fixed":
                say = "%s: heard twice, ok" % b
            elif v.startswith("rolling"):
                say = "%s: changes its code, can't be copied" % b
            else:
                say = "%s: unclear, press it again" % b
            self.ui.flash({"fixed": b + ": ok", "need 2 presses": "Got it - again"}.get(v, "No code heard" if code is None else b + ": " + v)[:16],
                          self.clock.now())
            self.log("Remote " + say[0].lower() + say[1:])
            self.log("Learn %s: %s" % (nm, v), quiet=True)
            if code is None:
                self.learn_msg = "%s: no code heard - hold the fob closer and try again" % nm
            elif v == "need 2 presses":
                self.learn_msg = "%s: got the first press - do it once more" % nm
            else:
                self.learn_msg = "%s: %s" % (nm, v)

    def step(self, feed=None):
        now = self.clock.now()
        c = self.cfg
        self.inp_dry = self.inp.dry_closed()
        req = self.inp_dry if c["dry_active"] == "CLOSED" else not self.inp_dry
        self.inp.poll_ac()
        self.radio.poll()
        if now - self.t_vbat > 2:
            self.vbat = self.inp.vbat(c["vbat_cal"])
            self.t_vbat = now
            self.mem_check(now)
        if now - self.t_hist >= 1:                # one reading a second for the web charts
            self.t_hist = now
            self.hist["hz"].add(self.inp.ac_hz)
            self.hist["rq"].add(1 if self.ctl.request_raw else 0)
            if self.hist["vb"].add(self.vbat):
                save_json(HIST_FILE, {k: {"d": h.pts["d"]} for k, h in self.hist.items()})
        self.sp.tick(now)
        self.ctl.ready = bool(self.prof.cur()) and not self.setup and self.radio.ready()
        self.ctl.tick(now, req, self.running_raw(now))
        st = self.ctl.state
        if st != self.last_state:
            if st == G.START_PRESS:
                self.beep(now, 0.15)
            if st in (G.IDLE, G.FAULT, G.RUNNING):
                self.save_stats()
            if st == G.FAULT:
                self.wake(now)
            self.last_state = st
        if now - self.t_rtc > 30:
            self.t_rtc = now
            rtc_save(0 if self.ctl.running() else now - self.ctl.last_running)
        if now - self.t_stats > 600:
            self.save_stats()
            self.t_stats = now
        if self.ctl.alarm and now - self.t_alarm_beep > 15:
            self.t_alarm_beep = now
            self.beep(now, 1.2, "beep_alarm")
        if now < self.beep_until:
            phase = (self.beep_until - now) if self.ctl.alarm else 0
            self.out.buzz.value(1 if (not self.ctl.alarm or int(phase * 5) % 2 == 0) else 0)
        else:
            self.out.buzz.value(0)
        self.out.led_run.value(1 if self.ctl.running() else (int(now * 4) % 2 if st in (G.START_PRESS, G.START_WAIT, G.STOP_PRESS, G.STOP_WAIT) else 0))
        self.out.led_flt.value(1 if st == G.FAULT and (self.ctl.alarm is False or int(now * 2) % 2) else 0)
        # user input
        evs = []
        n = self.enc.take()
        if c["enc_rev"]:
            n = -n
        if n:
            evs += ["cw"] * n if n > 0 else ["ccw"] * (-n)
        e = self.sw.poll(now)
        if e == "click":
            evs.append("click")
        elif e == "long":
            evs.append("back")
        if self.btn.poll(now):
            evs.append("back")
        if evs:
            if not self.wake(now):
                for ev in evs:
                    self.ui.event(ev, now)
            self.t_draw = 0
        if c["disp_off_m"] and now - self.t_input > c["disp_off_m"] * 60 and st != G.FAULT:
            self.disp.power(False)
        if self.disp.on and now - self.t_draw > 0.25:
            self.ui.draw(self.disp, now)
            self.disp.show()
            self.t_draw = now
        if self.pending:
            self.do_pending(now, feed)
        if self.reboot_at and now >= self.reboot_at:
            self.reboot_at = 0
            try:
                machine.reset()
            except Exception as e:
                print("reset", e)
        self.web.poll(now)

    def wake(self, now):
        self.t_input = now
        if not self.disp.on:
            self.disp.power(True)
            return True
        return False


def run():
    from machine import Pin
    if Pin(H.PIN_BTN, Pin.IN, Pin.PULL_UP).value() == 0 or Pin(H.PIN_ENC_SW, Pin.IN, Pin.PULL_UP).value() == 0:
        print("Safe mode - controller not started")
        return
    app = App()
    wdt = None
    t0 = time.ticks_ms()
    feed = lambda: wdt.feed() if wdt else None
    try:
        while True:
            try:
                app.step(feed)
            except Exception as e:
                app.out.all_off()
                app.log("Error: %s" % e)
                time.sleep_ms(500)
            if wdt is None and time.ticks_diff(time.ticks_ms(), t0) > 20000:
                wdt = machine.WDT(timeout=8000)
            if wdt:
                wdt.feed()
            time.sleep_ms(10)
    except KeyboardInterrupt:
        # Stopped from Thonny (Ctrl-C / Stop). The ESP32 watchdog can't be switched off once started, so keep feeding
        # it from a timer; otherwise it restarts the board 8 s later and Thonny loses the connection ("EOF").
        app.out.all_off()
        if wdt:
            try:
                tm = machine.Timer(0)
                tm.init(period=1000, mode=machine.Timer.PERIODIC, callback=lambda t: wdt.feed())
            except Exception as e:
                print("wdt timer", e)
        print("Controller stopped. Power cycle (or press RESET) to run it again.")


if __name__ == "__main__":
    run()
