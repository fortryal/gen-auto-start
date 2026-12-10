# gas_core.py - Generator Auto-Start core logic (hardware independent, runs on MicroPython and CPython)
# Predator 5000 (70143/71367) remote: START = press "2x" button twice slowly, STOP = press OFF once.

VERSION = "1.0.0"

# ----------------------------------------------------------------------------- settings
# key: (default, min, max, step, unit/choices, label)
SETTINGS = [
    ("mode",        "AUTO", None, None, ("AUTO", "MANUAL", "OFF"), "Mode"),
    ("dry_active",  "CLOSED", None, None, ("CLOSED", "OPEN"), "Start if"),
    ("req_on_s",    30,   0, 600, 5,   "s",   "Start delay"),
    ("req_off_s",   60,   0, 1800, 10, "s",   "Stop delay"),
    ("min_run_m",   30,   0, 240, 5,   "min", "Min run"),
    ("max_run_m",   0,    0, 1440, 30, "min", "Max run 0=off"),
    ("ex_en",       1,    0, 1, 1,     "bool", "Exercise"),
    ("ex_int_m",    600,  30, 690, 15, "min", "Exer every"),
    ("ex_run_m",    5,    1, 30, 1,    "min", "Exer run"),
    ("ex_boot_m",   10,   0, 120, 5,   "min", "Exer after boot 0=off"),
    ("detect",      "AC", None, None, ("AC", "BLIND"), "Run detect"),
    ("run_conf_s",  5,    1, 30, 1,    "s",   "Run confirm"),
    ("start_wait_s", 45,  10, 180, 5,  "s",   "Start timeout"),
    ("start_tries", 3,    1, 6, 1,     "",    "Start tries"),
    ("retry_wait_s", 60,  10, 600, 10, "s",   "Retry wait"),
    ("stop_wait_s", 45,   10, 180, 5,  "s",   "Stop timeout"),
    ("press_ms",    500,  100, 3000, 100, "ms", "Press time"),
    ("gap_ms",      1500, 300, 5000, 100, "ms", "Press gap"),
    ("start_press", 2,    1, 4, 1,     "",    "Start presses"),
    ("stop_press",  1,    1, 3, 1,     "",    "Stop presses"),
    ("pair_sig",    "START", None, None, ("START", "ON+OFF"), "Pair signal"),   # what Pair sends: Predator / WEN
    ("web_en",      1,    0, 1, 1,     "bool", "Wi-Fi/web"),
    ("vbat_cal",    1000, 800, 1200, 2, "x1000", "Vbat cal"),
    ("buzzer",      1,    0, 1, 1,     "bool", "Buzzer"),
    ("disp_off_m",  10,   0, 120, 5,   "min", "Screen off 0=never"),
    ("enc_rev",     0,    0, 1, 1,     "bool", "Knob reverse"),
    ("oled",        "SH1106", None, None, ("SH1106", "SSD1306"), "OLED type"),
    ("oled_flip",   1,    0, 1, 1,     "bool", "Screen flip"),   # lid mounts the OLED with its pins toward the bottom
]
# text settings (edited on the web page, not on the OLED)
DEFAULT_PIN = "1234"
DEFAULT_AP_PASS = "generator"
TEXT_SETTINGS = {"wifi_ssid": "", "wifi_pass": "", "ap_pass": "generator", "web_pin": "1234", "name": "GenAutoStart"}


def _norm(spec):
    if len(spec) == 6:      # choice setting
        k, d, _a, _b, choices, label = spec
        return k, d, None, None, None, choices, label
    k, d, lo, hi, step, unit, label = spec
    return k, d, lo, hi, step, unit, label


SPEC = [_norm(s) for s in SETTINGS]
SPEC_BY_KEY = {s[0]: s for s in SPEC}


def boot_since_run(cfg, saved=None):
    """Seconds since the generator last ran, as far as the controller knows at boot.
    saved = value carried across a soft / watchdog reset (None after a real power-up).
    After a power-up nothing is known, so the first exercise is scheduled ex_boot_m minutes after boot
    (0 = wait a full interval) instead of silently restarting the whole interval on every power cut."""
    full = cfg["ex_int_m"] * 60
    if saved is not None:
        return max(0, min(int(saved), full))
    if cfg.get("ex_boot_m", 0):
        return max(0, full - cfg["ex_boot_m"] * 60)
    return 0


def default_config():
    d = {s[0]: s[1] for s in SPEC}
    d.update(TEXT_SETTINGS)
    return d


def sanitize_config(cfg):
    out = default_config()
    for k, d in TEXT_SETTINGS.items():
        v = cfg.get(k, d)
        out[k] = v if isinstance(v, str) and len(v) <= 64 else d
    for k, d, lo, hi, step, unit, label in SPEC:
        v = cfg.get(k, d)
        if lo is None:                      # choice
            out[k] = v if v in unit else d
        else:
            try:
                v = int(v)
            except Exception:
                v = d
            out[k] = min(hi, max(lo, v))
    return out


# ----------------------------------------------------------------------------- generator profiles
# A profile = one generator + one remote: its radio codes plus the settings that depend on the generator.
# Everything else (inverter request, min/max run, Wi-Fi, display, buzzer) is shared by all profiles.
MAX_PROFILES = 4
PROFILE_KEYS = ("start_press", "stop_press", "pair_sig", "press_ms", "gap_ms", "start_wait_s", "stop_wait_s",
                "run_conf_s", "start_tries", "retry_wait_s", "detect", "ex_en", "ex_int_m", "ex_run_m")
# starting points offered when a profile is added; the user can change any of them afterwards
TEMPLATES = (
    ("Copy current", None),
    ("Predator", {"start_press": 2, "stop_press": 1, "pair_sig": "START", "press_ms": 500, "gap_ms": 1500, "ex_int_m": 600,
                  "start_wait_s": 45}),
    ("WEN", {"start_press": 1, "stop_press": 1, "pair_sig": "ON+OFF", "press_ms": 500, "gap_ms": 1500,
             "start_wait_s": 120}),
)


def _pname(s, fallback):
    s = "".join(ch for ch in str(s) if 32 <= ord(ch) < 127).strip()[:16]
    return s or fallback


class Profiles:
    """Up to MAX_PROFILES generator profiles. data = {"active": i, "list": [{"name", "rf", "cfg"}, ...]}.
    The live settings stay in cfg (config.json); the active profile's values are copied in when it is selected
    and copied back whenever settings are saved, so the controller code doesn't need to know about profiles."""

    def __init__(self, data, cfg):
        ok = isinstance(data, dict) and isinstance(data.get("list"), list) and data["list"]
        if not ok:      # no profiles file yet (first boot): start with one profile from the current setup
            data = {"active": 0, "list": [{"name": "Generator 1", "rf": {}, "cfg": {}}]}
        lst = []
        for i, p in enumerate(data["list"][:MAX_PROFILES]):
            if not isinstance(p, dict):
                continue
            lst.append({"name": _pname(p.get("name"), "Generator %d" % (i + 1)),
                        "rf": p.get("rf") if isinstance(p.get("rf"), dict) else {},
                        "cfg": p.get("cfg") if isinstance(p.get("cfg"), dict) else {}})
        if not lst:
            lst = [{"name": "Generator 1", "rf": {}, "cfg": {}}]
        a = data.get("active", 0)
        self.d = {"active": a if isinstance(a, int) and 0 <= a < len(lst) else 0, "list": lst}
        if not self.cur()["cfg"]:
            self.store(cfg)            # migrated profile: take the current settings

    def cur(self):
        return self.d["list"][self.d["active"]]

    def index(self):
        return self.d["active"]

    def names(self):
        return [p["name"] for p in self.d["list"]]

    def count(self):
        return len(self.d["list"])

    def store(self, cfg):
        """Copy the generator settings from cfg into the active profile."""
        self.cur()["cfg"] = {k: cfg[k] for k in PROFILE_KEYS if k in cfg}

    def apply(self, cfg):
        """Copy the active profile's settings into cfg (checked against the allowed ranges)."""
        merged = dict(cfg)
        merged.update(self.cur()["cfg"])
        clean = sanitize_config(merged)
        for k in PROFILE_KEYS:
            cfg[k] = clean[k]

    def select(self, i, cfg):
        if not (0 <= i < self.count()):
            return "no such profile"
        self.store(cfg)
        self.d["active"] = i
        self.apply(cfg)
        return None

    def add(self, name, cfg, template=0):
        if self.count() >= MAX_PROFILES:
            return "limit is %d profiles" % MAX_PROFILES
        self.store(cfg)
        vals = {k: cfg[k] for k in PROFILE_KEYS if k in cfg}
        t = TEMPLATES[template][1] if 0 <= template < len(TEMPLATES) else None
        if t:
            vals.update(t)
        self.d["list"].append({"name": _pname(name, "Generator %d" % (self.count() + 1)), "rf": {}, "cfg": vals})
        self.d["active"] = self.count() - 1
        self.apply(cfg)
        return None

    def rename(self, i, name):
        if not (0 <= i < self.count()):
            return "no such profile"
        self.d["list"][i]["name"] = _pname(name, self.d["list"][i]["name"])
        return None

    def delete(self, i, cfg):
        if self.count() <= 1:
            return "can't delete the only profile"
        if i == self.d["active"]:
            return "switch to another profile first"
        if not (0 <= i < self.count()):
            return "no such profile"
        self.store(cfg)
        del self.d["list"][i]
        if i < self.d["active"]:
            self.d["active"] -= 1
        return None


def adjust(cfg, key, direction):
    k, d, lo, hi, step, unit, label = SPEC_BY_KEY[key]
    v = cfg[key]
    if lo is None:
        i = (unit.index(v) + direction) % len(unit)
        cfg[key] = unit[i]
    else:
        cfg[key] = min(hi, max(lo, v + direction * step))


def fmt_setting(cfg, key):
    k, d, lo, hi, step, unit, label = SPEC_BY_KEY[key]
    v = cfg[key]
    if lo is None:
        return str(v)
    if unit == "bool":
        return "ON" if v else "OFF"
    if unit == "x1000":
        return "%d.%03d" % (v // 1000, v % 1000)
    if unit == "min" and v >= 60 and key in ("ex_int_m", "max_run_m"):
        return "%dh%02d" % (v // 60, v % 60)
    return "%d%s" % (v, unit)


# ----------------------------------------------------------------------------- helpers
class Delayed:
    """Boolean filter: output follows input only after it has been stable for on_s / off_s."""
    def __init__(self, value=False):
        self.out = value
        self.cand = value
        self.since = None

    def update(self, value, now, on_s, off_s):
        if value != self.cand:
            self.cand = value
            self.since = now
        if self.cand != self.out:
            need = on_s if self.cand else off_s
            if self.since is None or now - self.since >= need:
                self.out = self.cand
        return self.out


class Presser:
    """Non-blocking button presser for the fob. outputs: callable(name, bool)."""
    def __init__(self, outputs):
        self.outputs = outputs
        self.steps = []          # list of (name, state, duration_s)
        self.t_end = None
        self.cur = None

    def busy(self):
        return bool(self.steps) or self.cur is not None

    def press(self, name, count, press_s, gap_s, now):
        for i in range(count):
            self.steps.append((name, True, press_s))
            self.steps.append((name, False, gap_s if i < count - 1 else 0.3))
        self.tick(now)

    def abort(self):
        self.steps = []
        if self.cur:
            self.outputs(self.cur[0], False)
        self.cur = None

    def tick(self, now):
        while True:
            if self.cur is not None and now < self.t_end:
                return
            if self.cur is not None:
                self.cur = None
            if not self.steps:
                return
            name, state, dur = self.steps.pop(0)
            self.outputs(name, state)
            self.cur = (name, state)
            self.t_end = now + dur


# ----------------------------------------------------------------------------- controller
# After start_tries failed attempts (default 3) the controller enters FAULT and stops trying.
# It never retries on its own; only "Clear fault" (menu or web) or a generator started by hand ends FAULT.
IDLE, START_PRESS, START_WAIT, RETRY_WAIT, RUNNING, STOP_PRESS, STOP_WAIT, EXT_RUN, FAULT = range(9)
STATE_NAMES = ("IDLE", "STARTING", "CONFIRMING", "RETRY WAIT", "RUNNING", "STOPPING", "STOP CHECK", "RUN (EXT)", "FAULT")


class Controller:
    def __init__(self, cfg, outputs, log=None, stats=None, now=0.0, since_run=0):
        self.cfg = cfg
        self.presser = Presser(outputs)
        self.log = log or (lambda msg: None)
        self.stats = stats if stats is not None else {}
        for k in ("starts_ok", "starts_fail", "run_s", "exercises", "unexpected", "faults", "last_run_s"):
            self.stats.setdefault(k, 0)
        self.state = IDLE
        self.t_state = now
        self.reason = ""
        self.attempts = 0
        self.stop_attempts = 0
        self.t_run = None
        self.last_running = now - since_run      # exercise timer reference (see boot_since_run)
        self.req_f = Delayed(False)
        self.run_f = Delayed(False)
        self.pending = None          # manual command
        self.fault_msg = ""
        self.fault_kind = ""
        self.alarm = False
        self.unexpected_times = []
        self.request_raw = False
        self.running_raw = False
        self.blind_running = False
        self.msg = "Ready"

    # --- commands from UI
    def cmd(self, name):
        self.pending = name

    # --- derived info
    def running(self):
        return self.run_f.out

    def request(self):
        return self.req_f.out

    def run_time(self, now):
        return (now - self.t_run) if (self.t_run is not None and self.state in (RUNNING, STOP_PRESS, STOP_WAIT, EXT_RUN)) else 0

    def exercise_left(self, now):
        if not self.cfg["ex_en"]:
            return None
        return max(0, self.cfg["ex_int_m"] * 60 - (now - self.last_running))

    def _set(self, st, now, msg=None):
        self.state = st
        self.t_state = now
        if msg:
            self.msg = msg
            self.log(msg)

    def _begin_start(self, now, reason):
        c = self.cfg
        self.reason = reason
        self.attempts += 1
        self.presser.press("START", c["start_press"], c["press_ms"] / 1000, c["gap_ms"] / 1000, now)
        self._set(START_PRESS, now, "Start try %d/%d (%s)" % (self.attempts, c["start_tries"], reason.lower()))

    def _begin_stop(self, now, why):
        c = self.cfg
        self.stop_attempts += 1
        self.presser.press("STOP", c["stop_press"], c["press_ms"] / 1000, c["gap_ms"] / 1000, now)
        self._set(STOP_PRESS, now, "Stop try %d/3 (%s)" % (self.stop_attempts, why))

    def _fault(self, now, msg, kind):
        self.fault_msg = msg
        self.fault_kind = kind
        self.alarm = True
        self.stats["faults"] += 1
        self._set(FAULT, now, "FAULT: " + msg)

    def _ended_run(self, now):
        if self.t_run is not None:
            dur = now - self.t_run
            self.stats["run_s"] += int(dur)
            self.stats["last_run_s"] = int(dur)
        self.t_run = None

    # --- main tick
    def tick(self, now, request_raw, running_raw):
        c = self.cfg
        self.request_raw = request_raw
        self.running_raw = running_raw
        self.presser.tick(now)
        if c["detect"] == "BLIND":
            running_raw = self.blind_running
        req = self.req_f.update(request_raw, now, c["req_on_s"], c["req_off_s"])
        run = self.run_f.update(running_raw, now, c["run_conf_s"], 10)
        if run:
            self.last_running = now
        mode = c["mode"]
        cmd, self.pending = self.pending, None
        st = self.state
        el = now - self.t_state

        if cmd == "clear":
            self.alarm = False
            if st == FAULT:
                self.attempts = 0
                self.stop_attempts = 0
                self._set(IDLE, now, "Fault cleared")
                return
        if cmd == "ack":
            self.alarm = False
        if cmd in ("test_start", "test_stop", "test_aux"):
            if not self.presser.busy():
                nm = cmd[5:].upper()
                self.presser.press(nm, 1, c["press_ms"] / 1000, 0.3, now)
                self.msg = "Test press " + nm
                self.log(self.msg)
            return

        if mode == "OFF" and st not in (IDLE, EXT_RUN, FAULT):
            self.presser.abort()
            if run:
                self.t_run = self.t_run or now
                self._set(EXT_RUN, now, "Mode OFF - not controlling")
            else:
                self._set(IDLE, now, "Mode OFF")
            return

        want_demand = mode == "AUTO" and req
        ex_due = (mode in ("AUTO", "MANUAL") and c["ex_en"] and now - self.last_running >= c["ex_int_m"] * 60)

        if st == IDLE:
            if run:
                self.t_run = now
                self._set(EXT_RUN, now, "Gen running (started outside)")
            elif mode != "OFF":
                self.attempts = 0
                self.stop_attempts = 0
                if cmd == "start":
                    self._begin_start(now, "MANUAL")
                elif cmd == "exercise":
                    self._begin_start(now, "EXERCISE")
                elif want_demand:
                    self._begin_start(now, "DEMAND")
                elif ex_due:
                    self._begin_start(now, "EXERCISE")

        elif st == START_PRESS:
            if cmd == "stop":
                self.presser.abort(); self._set(IDLE, now, "Start cancelled")
            elif not self.presser.busy():
                if c["detect"] == "BLIND":
                    self.blind_running = True
                self._set(START_WAIT, now)

        elif st == START_WAIT:
            if run:
                self.stats["starts_ok"] += 1
                if self.reason == "EXERCISE":
                    self.stats["exercises"] += 1
                self.t_run = now
                self._set(RUNNING, now, "Running (%s)" % self.reason.lower())
            elif cmd == "stop":
                self._begin_stop(now, "manual")
            elif el >= c["start_wait_s"]:
                self.stats["starts_fail"] += 1
                if self.attempts < c["start_tries"]:
                    self._set(RETRY_WAIT, now, "Try %d/%d failed, next in %ds" % (self.attempts, c["start_tries"], c["retry_wait_s"]))
                else:
                    self._fault(now, "Try %d/%d failed. No more tries" % (self.attempts, c["start_tries"]), "start")

        elif st == RETRY_WAIT:
            still = (self.reason == "DEMAND" and want_demand) or self.reason in ("MANUAL", "EXERCISE")
            if run:
                self.t_run = now
                self.stats["starts_ok"] += 1
                self._set(RUNNING, now, "Running (late start)")
            elif cmd == "stop" or not still:
                self._set(IDLE, now, "Start abandoned")
            elif el >= c["retry_wait_s"]:
                self._begin_start(now, self.reason)

        elif st == RUNNING:
            rt = now - self.t_run
            if not run:
                self._ended_run(now)
                self.stats["unexpected"] += 1
                self.unexpected_times = [t for t in self.unexpected_times if now - t < 3600] + [now]
                self.blind_running = False
                if len(self.unexpected_times) >= 3:
                    self._fault(now, "Gen stopped by itself 3x in 1h", "unexpected")
                elif want_demand:
                    self.attempts = 0
                    self.log("Gen stopped unexpectedly - restarting")
                    self._begin_start(now, "DEMAND")
                else:
                    self._set(IDLE, now, "Gen stopped unexpectedly")
                return
            if self.reason == "EXERCISE" and want_demand:
                self.reason = "DEMAND"
                self.msg = "Exercise -> demand run"; self.log(self.msg)
            if cmd == "stop":
                self.stop_attempts = 0; self._begin_stop(now, "manual")
            elif c["max_run_m"] and rt >= c["max_run_m"] * 60:
                self.stop_attempts = 0; self._begin_stop(now, "max run time")
            elif self.reason == "DEMAND" and not want_demand and rt >= c["min_run_m"] * 60:
                self.stop_attempts = 0; self._begin_stop(now, "battery charged" if mode == "AUTO" else "mode " + mode)
            elif self.reason == "EXERCISE" and rt >= c["ex_run_m"] * 60:
                self.stop_attempts = 0; self._begin_stop(now, "exercise done")

        elif st == STOP_PRESS:
            if not self.presser.busy():
                if c["detect"] == "BLIND":
                    self.blind_running = False
                self._set(STOP_WAIT, now)

        elif st == STOP_WAIT:
            if not run:
                self._ended_run(now)
                self._set(IDLE, now, "Stopped. Ran %dm" % (self.stats["last_run_s"] // 60))
            elif el >= c["stop_wait_s"]:
                if self.stop_attempts < 3:
                    self._begin_stop(now, "gen still on")
                else:
                    self._fault(now, "Stop 3/3 failed. Gen still on", "stop")

        elif st == EXT_RUN:
            if not run:
                self._ended_run(now)
                self._set(IDLE, now, "Gen stopped")
            elif cmd == "stop":
                self.stop_attempts = 0; self._begin_stop(now, "manual")
            elif want_demand:
                self.reason = "DEMAND"
                self._set(RUNNING, now, "Taking over running gen (demand)")

        elif st == FAULT:
            if self.fault_kind != "stop" and run:
                self.alarm = False
                self.t_run = now
                self._set(EXT_RUN, now, "Gen running - fault cleared")
            elif self.fault_kind == "stop" and not run:
                self._ended_run(now)
                self._set(IDLE, now, "Gen now stopped - fault cleared")
