# main.py - Gen Auto-Start Controller, firmware 1.0.0 for PCB Rev A (ESP32-S3-WROOM-1 + CC1101 module), MicroPython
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
        self.cfg = G.sanitize_config(load_json(CFG_FILE, {}))
        self.stats = load_json(STATS_FILE, {})
        self.events = []
        now = self.clock.now()
        self.prof = G.Profiles(load_json(PROF_FILE, None), self.cfg)
        self.prof.apply(self.cfg)
        self.save_profiles()
        self.radio = H.Radio(lambda fn, d: self.prof.cur()["rf"], lambda fn, d: self.save_profiles())
        saved = rtc_load()
        self.ctl = G.Controller(self.cfg, self.press, log=self.log, stats=self.stats, now=now,
                                since_run=G.boot_since_run(self.cfg, saved))
        self.t_rtc = now
        self.enc = H.Encoder()
        self.sw = H.Button(H.PIN_ENC_SW)
        self.btn = H.Button(H.PIN_BTN)
        self.disp = H.Display(self.cfg["oled"], flip=self.cfg.get("oled_flip", 1))
        self.ui = U.UI(self)
        import gas_web
        self.web = gas_web.Web(self)
        self.web.start(now)
        self.vbat = 0.0
        self.inp_dry = False
        self.t_input = now
        self.t_stats = now
        self.t_draw = 0
        self.t_vbat = 0
        self.pending = None
        self.reboot_at = 0
        self.learn_msg = ""          # last learn result, shown on the web Radio page
        self.last_state = self.ctl.state
        self.beep_until = 0
        self.t_alarm_beep = 0
        try:
            rc = machine.reset_cause()
            why = {getattr(machine, k, -1): w for k, w in (("PWRON_RESET", "power on"), ("HARD_RESET", "reset/crash"),
                   ("WDT_RESET", "watchdog"), ("SOFT_RESET", "soft reboot"), ("DEEPSLEEP_RESET", "deep sleep"))}.get(rc, str(rc))
        except Exception:
            why = "?"
        self.log("Boot v%s (%s), profile %s, %s" % (G.VERSION, why, self.prof.cur()["name"], self.radio.info()))
        ex = self.ctl.exercise_left(now)
        if ex is not None:
            self.log("Exercise timer %s: next in %d min" % ("restored" if saved is not None else "after power-up", ex // 60))
        if self.cfg["web_pin"] == G.DEFAULT_PIN:
            self.log("Web PIN is still the default - web buttons locked")

    # ---------------------------------------------------------------- radio "presses"
    def press(self, name, state):
        """Called by the controller's Presser for START/STOP presses (state True = pressed)."""
        if state:
            self.radio.press(name, self.cfg["press_ms"])

    # ---------------------------------------------------------------- persistence
    def log(self, msg):
        now = self.clock.now()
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

    def pair_send(self):
        """Send the pairing signal for the profile's generator: Predator = hold START 2.5 s,
        WEN = ON and OFF pressed together (about 1 s)."""
        if self.cfg.get("pair_sig") == "ON+OFF":
            ok = self.radio.press("BOTH", 1000)
            return "Sent ON+OFF" if ok else "No radio code"
        ok = self.radio.press("START", 2500)
        return "Sent START" if ok else "No radio code"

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
        self.log("Switching to %s..." % self.prof.names()[i] if 0 <= i < self.prof.count() else "Switch: bad profile")
        err = self.prof.select(i, self.cfg)
        if err:
            return err
        self.radio.db = self.prof.cur()["rf"]
        save_json(CFG_FILE, self.cfg)
        self.save_profiles()
        self.log("Profile: %s (%s)" % (self.prof.cur()["name"], self.radio.info()))
        return None

    def add_profile(self, name, template=0):
        if self.profile_busy():
            return "only when IDLE"
        self.log("Adding profile %s..." % name)
        err = self.prof.add(name, self.cfg, template)
        if err:
            return err
        self.radio.db = self.prof.cur()["rf"]
        save_json(CFG_FILE, self.cfg)
        self.save_profiles()
        self.log("Profile added: %s" % self.prof.cur()["name"])
        return None

    def copy_codes(self, src):
        """Copy the remote codes of profile src into the profile in use (an independent copy)."""
        if self.profile_busy():
            return "only when IDLE"
        if not (0 <= src < self.prof.count()) or src == self.prof.index():
            return "pick another profile"
        rf = self.prof.d["list"][src]["rf"]
        if not rf.get("active"):
            return "that profile has no codes"
        cur = self.prof.cur()["rf"]
        cur.clear()                                # in place: the radio uses this dict
        cur.update(json.loads(json.dumps(rf)))
        self.save_profiles()
        self.log("Codes copied from %s to %s" % (self.prof.d["list"][src]["name"], self.prof.cur()["name"]))
        return None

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
            self.log("Profile deleted: %s" % name)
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
        self.log("Stats reset")

    def factory_reset(self, everything=False):
        """everything=False: all shared settings (incl. Wi-Fi, passwords, PIN) back to factory values; the generator
        profiles, their codes and generator settings are kept. everything=True: also erase every profile and code,
        the stats and the log. Either way the controller restarts about 2 s later so the defaults take effect."""
        if self.profile_busy():
            return "only when IDLE"
        import os
        if everything:
            for fn in (PROF_FILE, STATS_FILE, LOG_FILE, CFG_FILE):
                try:
                    os.remove(fn)
                except OSError:
                    pass
            print("Factory reset: everything erased")
        else:
            cfg = G.default_config()
            self.prof.apply(cfg)               # keep the active generator profile's settings
            save_json(CFG_FILE, cfg)
            self.log("Factory reset: settings")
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
                                                                                gc.mem_free() // 1024))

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
        cfg = G.default_config()
        if isinstance(data.get("config"), dict):
            cfg.update(data["config"])
        cfg = G.sanitize_config(cfg)
        prof = G.Profiles(data.get("profiles"), cfg)
        if not isinstance(data.get("profiles"), dict):
            return "backup has no generator profiles"
        prof.apply(cfg)
        stats = data.get("stats") if isinstance(data.get("stats"), dict) else self.stats
        save_json(PROF_FILE, prof.d)
        save_json(CFG_FILE, cfg)
        save_json(STATS_FILE, stats)
        self.log("Backup restored (%d profiles), restarting" % prof.count())
        self.reboot_at = self.clock.now() + 2
        return None

    # ---------------------------------------------------------------- loop
    def running_raw(self, now):
        """Is the generator running? AC sense says so (BLIND mode is handled inside the controller)."""
        return self.inp.ac_present()

    def beep(self, now, dur):
        if self.cfg["buzzer"]:
            self.beep_until = max(self.beep_until, now + dur)

    def do_pending(self, now, feed):
        p, self.pending = self.pending, None
        if p and p[0] == "learn":
            nm = p[1]
            pulses = self.radio.capture(1500, feed=feed)
            code = self.radio.learn(nm, pulses)
            v = self.radio.verdict(nm)
            if code is None:
                self.ui.flash("No code heard", self.clock.now())
            elif v == "need 2 presses":
                self.ui.flash("Got it - again", self.clock.now())
            else:
                self.ui.flash("%s: %s" % (nm, v), self.clock.now())
            self.log("Learn %s: %s (%s)" % (nm, v, "ok" if code else "no code"))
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
            self.beep(now, 1.2)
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
                app.log("ERR %s" % e)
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
