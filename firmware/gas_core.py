# gas_core.py - Generator Auto-Start core logic (hardware independent, runs on MicroPython and CPython)
# Predator 5000 (70143/71367) remote: START = press "2x" button twice slowly, STOP = press OFF once.

VERSION = "1.1.0"

# ----------------------------------------------------------------------------- settings
# key: (default, min, max, step, unit, label)  or  (default, None, None, None, choices, label)
SETTINGS = [
    # running automatically
    ("mode",        "AUTO", None, None, ("AUTO", "MANUAL"), "Mode"),
    ("dry_active",  "CLOSED", None, None, ("CLOSED", "OPEN"), "Inverter signal"),
    ("req_on_s",    10,   0, 600, 5,   "s",   "Start delay"),
    ("req_off_s",   10,   0, 1800, 5,  "s",   "Stop delay"),
    ("min_run_m",   5,    0, 240, 5,   "min", "Min run"),
    ("max_run_m",   0,    0, 2880, 60, "min", "Max run 0=off"),
    # start and stop checks
    ("run_conf_s",  10,   1, 60, 1,    "s",   "On confirm"),
    ("off_conf_s",  10,   1, 60, 1,    "s",   "Off confirm"),
    ("tries",       3,    1, 6, 1,     "",    "Tries"),
    ("retry_wait_s", 20,  5, 600, 5,   "s",   "Rest between"),
    # exercise runs
    ("ex_en",       1,    0, 1, 1,     "bool", "Exercise"),
    ("ex_int_m",    540,  60, 690, 30, "min", "Exer every"),
    ("ex_run_m",    5,    1, 30, 1,    "min", "Exer run"),
    ("ex_boot_m",   10,   0, 120, 5,   "min", "After boot 0=off"),
    # this box
    ("detect",      "AC", None, None, ("AC", "BLIND"), "AC leads"),
    ("vbat_cal",    1000, 800, 1200, 2, "x1000", "Batt adjust"),
    ("disp_off_m",  10,   0, 120, 5,   "min", "Screen off 0=never"),
    ("enc_rev",     0,    0, 1, 1,     "bool", "Knob reverse"),
    ("oled_flip",   1,    0, 1, 1,     "bool", "Screen flip"),   # lid mounts the OLED with its pins toward the bottom
    ("web_en",      1,    0, 1, 1,     "bool", "Wi-Fi/web"),
    # sound
    ("beep_start",  1,    0, 1, 1,     "bool", "Start beep"),
    ("beep_alarm",  1,    0, 1, 1,     "bool", "Alarm"),
    # the generator in use (each generator keeps its own copy, see PROFILE_KEYS)
    ("start_press", 2,    1, 4, 1,     "",    "Start presses"),
    ("stop_press",  1,    1, 3, 1,     "",    "Stop presses"),
    ("start_ms",    500,  100, 5000, 100, "ms", "Start hold"),
    ("stop_ms",     500,  100, 5000, 100, "ms", "Stop hold"),
    ("gap_ms",      1500, 200, 5000, 100, "ms", "Press gap"),
    ("start_wait_s", 30,  5, 300, 5,   "s",   "Start wait"),
    ("stop_wait_s", 30,   5, 600, 5,   "s",   "Stop wait"),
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


def migrate_config(cfg):
    """Turn a 1.0.0 config.json into 1.1.0 keys (a copy; the values the user chose are kept)."""
    c = dict(cfg) if isinstance(cfg, dict) else {}
    if "buzzer" in c:
        c.setdefault("beep_start", c["buzzer"])
        c.setdefault("beep_alarm", c["buzzer"])
    if "start_tries" in c:
        c.setdefault("tries", c["start_tries"])
    if "press_ms" in c:
        c.setdefault("start_ms", c["press_ms"])
        c.setdefault("stop_ms", c["press_ms"])
    if c.get("mode") == "OFF":
        c["mode"] = "MANUAL"
    return c


def sanitize_config(cfg):
    cfg = migrate_config(cfg)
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


# ----------------------------------------------------------------------------- generators
# A generator = one machine + its remote: its radio codes plus the few settings that depend on the machine.
# Everything else (inverter request, run times, checks, exercise, Wi-Fi, display, sound) belongs to the box.
MAX_PROFILES = 4
PROFILE_KEYS = ("start_press", "stop_press", "start_ms", "stop_ms", "gap_ms", "start_wait_s", "stop_wait_s")
# makes: starting settings, the pairing signal, and the label shown to the user
MAKES = {
    "pred": {"label": "Predator 5000", "short": "Predator", "pair": "START",
             "cfg": {"start_press": 2, "stop_press": 1, "start_ms": 500, "stop_ms": 500, "gap_ms": 1500,
                     "start_wait_s": 30, "stop_wait_s": 30}},
    "wen": {"label": "WEN DF452iX", "short": "WEN", "pair": "ON+OFF",
            "cfg": {"start_press": 1, "stop_press": 1, "start_ms": 500, "stop_ms": 500, "gap_ms": 1500,
                    "start_wait_s": 120, "stop_wait_s": 30}},
    "custom": {"label": "Other generator", "short": "Generator", "pair": None,
               "cfg": {"start_press": 1, "stop_press": 1, "start_ms": 500, "stop_ms": 500, "gap_ms": 1500,
                       "start_wait_s": 60, "stop_wait_s": 30}},
}


def _pname(s, fallback):
    s = "".join(ch for ch in str(s) if 32 <= ord(ch) < 127).strip()[:20]
    return s or fallback


def _guess_make(p):
    """1.0.0 profiles had no make: WEN if its name or pairing signal says so, otherwise Predator."""
    if p.get("make") in MAKES:
        return p["make"]
    c = p.get("cfg") if isinstance(p.get("cfg"), dict) else {}
    if "wen" in str(p.get("name", "")).lower() or c.get("pair_sig") == "ON+OFF":
        return "wen"
    return "pred"


def _clean_pcfg(c, make):
    """A generator's own settings, checked; 1.0.0 press_ms becomes the start and stop press lengths."""
    c = migrate_config(c)
    base = dict(MAKES[make]["cfg"])
    for k in PROFILE_KEYS:
        if k in c:
            base[k] = c[k]
    full = default_config()
    full.update(base)
    full = sanitize_config(full)
    return {k: full[k] for k in PROFILE_KEYS}


class Profiles:
    """Up to MAX_PROFILES generators. data = {"active": i, "list": [{"name", "make", "rf", "cfg"}, ...]}.
    The list may be empty (a new or factory-reset box). The live settings stay in cfg (config.json); the generator
    in use has its PROFILE_KEYS copied in when it is selected and copied back whenever settings are saved."""

    def __init__(self, data, cfg):
        lst = []
        if isinstance(data, dict) and isinstance(data.get("list"), list):
            for i, p in enumerate(data["list"][:MAX_PROFILES]):
                if not isinstance(p, dict):
                    continue
                mk = _guess_make(p)
                lst.append({"name": _pname(p.get("name"), "Generator %d" % (i + 1)), "make": mk,
                            "rf": p.get("rf") if isinstance(p.get("rf"), dict) else {},
                            "cfg": _clean_pcfg(p.get("cfg") if isinstance(p.get("cfg"), dict) else {}, mk)})
        a = data.get("active", 0) if isinstance(data, dict) else 0
        self.d = {"active": a if isinstance(a, int) and 0 <= a < len(lst) else 0, "list": lst}

    def cur(self):
        return self.d["list"][self.d["active"]] if self.d["list"] else None

    def index(self):
        return self.d["active"] if self.d["list"] else -1

    def names(self):
        return [p["name"] for p in self.d["list"]]

    def count(self):
        return len(self.d["list"])

    def store(self, cfg):
        """Copy the generator settings from cfg into the generator in use."""
        if self.cur():
            self.cur()["cfg"] = {k: cfg[k] for k in PROFILE_KEYS if k in cfg}

    def apply(self, cfg):
        """Copy the in-use generator's settings into cfg (checked against the allowed ranges)."""
        if not self.cur():
            return
        merged = dict(cfg)
        merged.update(self.cur()["cfg"])
        clean = sanitize_config(merged)
        for k in PROFILE_KEYS:
            cfg[k] = clean[k]

    def select(self, i, cfg):
        if not (0 <= i < self.count()):
            return "no such generator"
        self.store(cfg)
        self.d["active"] = i
        self.apply(cfg)
        return None

    def add(self, name, make, cfg, use=True):
        """Add a generator with its make's starting settings and no codes. The first one is always used."""
        if self.count() >= MAX_PROFILES:
            return "limit is %d generators" % MAX_PROFILES
        if make not in MAKES:
            make = "custom"
        self.store(cfg)
        self.d["list"].append({"name": _pname(name, self.auto_name(make)), "make": make, "rf": {},
                               "cfg": dict(MAKES[make]["cfg"])})
        if use or self.count() == 1:
            self.d["active"] = self.count() - 1
            self.apply(cfg)
        return None

    def auto_name(self, make):
        """'Predator 1', 'WEN 2', ... the first name of that make not already taken."""
        pre = MAKES.get(make, MAKES["custom"])["short"]
        n = 1
        while "%s %d" % (pre, n) in self.names():
            n += 1
        return "%s %d" % (pre, n)

    def rename(self, i, name):
        if not (0 <= i < self.count()):
            return "no such generator"
        self.d["list"][i]["name"] = _pname(name, self.d["list"][i]["name"])
        return None

    def delete(self, i, cfg):
        if not (0 <= i < self.count()):
            return "no such generator"
        if i == self.d["active"]:
            return "use another generator first"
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
    if unit == "ms":
        return "%d.%ds" % (v // 1000, (v % 1000) // 100)
    return "%d%s" % (v, unit)


# ----------------------------------------------------------------------------- chart history
class History:
    """Readings for the web charts. 'm' = the last 60 one-second readings. 'h' = 60 one-minute points and
    'd' = 96 fifteen-minute points, each [lowest, average, highest], so a short dip still shows."""
    SPAN = {"h": (60, 60), "d": (900, 96)}       # seconds per point, number of points

    def __init__(self, saved=None):
        self.m = []
        self.pts = {"h": [], "d": []}
        self.acc = {"h": None, "d": None}
        if isinstance(saved, dict) and isinstance(saved.get("d"), list):
            self.pts["d"] = [p for p in saved["d"] if isinstance(p, list) and len(p) == 3][-96:]

    def add(self, v):
        """Call once a second with the new reading."""
        self.m.append(round(v, 2))
        if len(self.m) > 60:
            self.m.pop(0)
        done = False
        for r, (sec, n) in self.SPAN.items():
            a = self.acc[r] or [v, 0.0, v, 0]
            a[0] = min(a[0], v); a[1] += v; a[2] = max(a[2], v); a[3] += 1
            self.acc[r] = a
            if a[3] >= sec:
                self.pts[r].append([round(a[0], 2), round(a[1] / a[3], 2), round(a[2], 2)])
                if len(self.pts[r]) > n:
                    self.pts[r].pop(0)
                self.acc[r] = None
                done = done or r == "d"
        return done             # True when a new day point was added (time to save it)

    def get(self, r):
        return self.m if r == "m" else self.pts.get(r, [])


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
# Why a run started, and why a stop was sent, in the words the History shows
WHY_START = {"DEMAND": "inverter asked for power", "EXERCISE": "exercise run", "MANUAL": "you asked"}


def cap(s):
    """'START' -> 'Start' (MicroPython's str has no title method)."""
    return s[:1].upper() + s[1:].lower()


def run_len(s):
    """'42 min' or '1 h 05 min' for the History."""
    m = int(s) // 60
    return "%d min" % m if m < 60 else "%d h %02d min" % (m // 60, m % 60)

# After `tries` failed starts (default 3), or `tries` stop attempts that leave it running, the controller enters
# FAULT and stops trying.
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
        self.ready = True            # the app clears this when there is no generator or no radio code to send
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
        self.presser.press("START", c["start_press"], c["start_ms"] / 1000, c["gap_ms"] / 1000, now)
        if self.attempts == 1:
            msg = "Starting (%s)" % WHY_START.get(reason, reason.lower())
        else:
            msg = "Trying to start again (%d of %d)" % (self.attempts, c["tries"])
        self._set(START_PRESS, now, msg)

    def _begin_stop(self, now, why):
        c = self.cfg
        self.stop_attempts += 1
        self.presser.press("STOP", c["stop_press"], c["stop_ms"] / 1000, c["gap_ms"] / 1000, now)
        if self.stop_attempts == 1:
            msg = "Stopping (%s)" % why
        else:
            msg = "Still running, pressing Stop again (%d of %d)" % (self.stop_attempts, c["tries"])
        self._set(STOP_PRESS, now, msg)

    def _fault(self, now, msg, kind):
        self.fault_msg = msg
        self.fault_kind = kind
        self.alarm = True
        self.stats["faults"] += 1
        self._set(FAULT, now, "Alarm: " + msg)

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
        run = self.run_f.update(running_raw, now, c["run_conf_s"], c["off_conf_s"])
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
                self._set(IDLE, now, "Alarm cleared")
                return
        if cmd == "ack":
            self.alarm = False
        if cmd in ("test_start", "test_stop", "test_aux"):
            if not self.presser.busy():
                nm = cmd[5:].upper()
                self.presser.press(nm, 1, (c["stop_ms"] if nm == "STOP" else c["start_ms"]) / 1000, 0.3, now)
                self.msg = "Sent %s (test)" % cap(nm)
                self.log(self.msg)
            return

        # MANUAL: only Start and Stop from the user. No automatic starts, no exercise runs, and a run already going
        # keeps going until Stop (or the max run time).
        want_demand = mode == "AUTO" and req
        ex_due = (mode == "AUTO" and c["ex_en"] and now - self.last_running >= c["ex_int_m"] * 60)

        if st == IDLE:
            if run:
                self.t_run = now
                self._set(EXT_RUN, now, "Running (started by hand)")
            elif not self.ready:
                if cmd in ("start", "exercise"):
                    self.msg = "No generator set up"; self.log(self.msg)
            else:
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
                self._set(RUNNING, now, "Running (%s)" % WHY_START.get(self.reason, self.reason.lower()))
            elif cmd == "stop":
                self._begin_stop(now, "you asked")
            elif el >= c["start_wait_s"]:
                self.stats["starts_fail"] += 1
                if self.attempts < c["tries"]:
                    self._set(RETRY_WAIT, now, "Didn't start, trying again in %ds" % c["retry_wait_s"])
                else:
                    self._fault(now, "didn't start after %d %s" % (self.attempts, "try" if self.attempts == 1 else "tries"), "start")

        elif st == RETRY_WAIT:
            still = (self.reason == "DEMAND" and want_demand) or self.reason in ("MANUAL", "EXERCISE")
            if run:
                self.t_run = now
                self.stats["starts_ok"] += 1
                self._set(RUNNING, now, "Running (it started late)")
            elif cmd == "stop" or not still:
                self._set(IDLE, now, "Stopped trying: no longer needed")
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
                    self._fault(now, "stopped by itself 3 times in an hour", "unexpected")
                elif want_demand:
                    self.attempts = 0
                    self.log("Stopped by itself, starting it again")
                    self._begin_start(now, "DEMAND")
                else:
                    self._set(IDLE, now, "Stopped by itself")
                return
            if self.reason == "EXERCISE" and want_demand:
                self.reason = "DEMAND"
                self.msg = "Inverter asked for power: keeps running"; self.log(self.msg)
            if cmd == "stop":
                self.stop_attempts = 0; self._begin_stop(now, "you asked")
            elif c["max_run_m"] and rt >= c["max_run_m"] * 60:
                self.stop_attempts = 0; self._begin_stop(now, "longest run reached")
            elif mode == "AUTO" and self.reason == "DEMAND" and not want_demand and rt >= c["min_run_m"] * 60:
                self.stop_attempts = 0; self._begin_stop(now, "inverter is done")
            elif mode == "AUTO" and self.reason == "EXERCISE" and rt >= c["ex_run_m"] * 60:
                self.stop_attempts = 0; self._begin_stop(now, "exercise run done")

        elif st == STOP_PRESS:
            if not self.presser.busy():
                if c["detect"] == "BLIND":
                    self.blind_running = False
                self._set(STOP_WAIT, now)

        elif st == STOP_WAIT:
            if not run:
                self._ended_run(now)
                self._set(IDLE, now, "Stopped after " + run_len(self.stats["last_run_s"]))
            elif el >= c["stop_wait_s"]:
                if self.stop_attempts < c["tries"]:
                    self._begin_stop(now, "still running")
                else:
                    self._fault(now, "didn't stop after %d %s" % (self.stop_attempts, "try" if self.stop_attempts == 1 else "tries"), "stop")

        elif st == EXT_RUN:
            if not run:
                self._ended_run(now)
                self._set(IDLE, now, "Stopped (it was started by hand)")
            elif cmd == "stop":
                self.stop_attempts = 0; self._begin_stop(now, "you asked")
            elif want_demand:
                self.reason = "DEMAND"
                self._set(RUNNING, now, "Inverter asked for power: the box will stop it when done")

        elif st == FAULT:
            if self.fault_kind != "stop" and run:
                self.alarm = False
                self.t_run = now
                self._set(EXT_RUN, now, "Running now, alarm cleared")
            elif self.fault_kind == "stop" and not run:
                self._ended_run(now)
                self._set(IDLE, now, "Stopped now, alarm cleared")
