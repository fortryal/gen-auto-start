# gas_hw.py - hardware drivers for the Gen Auto-Start PCB Rev A (ESP32-S3-WROOM-1 module on the board, MicroPython)
from machine import Pin, I2C, SoftI2C, ADC
import framebuf
import time
import gas_core as G
import rf_proto as P

# ---------------------------------------------------------------- pin map (matches PCB Rev A)
PIN_BUZZ, PIN_LED_RUN, PIN_LED_FLT = 47, 38, 2
PIN_ENC_A, PIN_ENC_B, PIN_ENC_SW, PIN_BTN = 42, 41, 40, 39
PIN_DRY, PIN_AC = 48, 4
PIN_ADC_VBAT = 9
PIN_SDA, PIN_SCL = 5, 6
RF_PINS = dict(sck=12, mosi=11, miso=13, cs=10, gdo0=14, gdo2=21)
VBAT_DIV = (150.0 + 6.8) / 6.8



def _irq(pin, handler, trigger):
    """Attach a pin interrupt as a hard IRQ: it runs the moment the edge arrives, even while the main loop is
    busy in a blocking call (web socket, display write, flash save). A soft IRQ waits in MicroPython's small
    scheduler queue and is dropped when that queue is full, which loses AC pulses and button presses."""
    try:
        pin.irq(handler, trigger, hard=True)
    except TypeError:
        pin.irq(handler, trigger)


class Outputs:
    def __init__(self):
        self.buzz = Pin(PIN_BUZZ, Pin.OUT, value=0)
        self.led_run = Pin(PIN_LED_RUN, Pin.OUT, value=0)
        self.led_flt = Pin(PIN_LED_FLT, Pin.OUT, value=0)

    def all_off(self):
        self.buzz.value(0)


class Inputs:
    def __init__(self):
        self.dry = Pin(PIN_DRY, Pin.IN, Pin.PULL_UP)
        self.ac = Pin(PIN_AC, Pin.IN, Pin.PULL_UP)
        self.ac_count = 0
        self.ac_hz = 0.0
        self.t_ac = time.ticks_ms()
        self.t_edge = time.ticks_us()
        _irq(self.ac, self._ac_edge, Pin.IRQ_RISING)
        self.adc_v = ADC(Pin(PIN_ADC_VBAT), atten=ADC.ATTN_11DB)

    def _ac_edge(self, _p):
        # The optocoupler's output rises slowly at each zero crossing, and noise on that slow edge can fire the
        # interrupt more than once (the first board read 84 Hz on 60 Hz mains). Count at most one edge per 4 ms:
        # a half cycle is 8.3 ms at 60 Hz and 10 ms at 50 Hz.
        t = time.ticks_us()
        if time.ticks_diff(t, self.t_edge) >= 4000:
            self.ac_count += 1
            self.t_edge = t

    def dry_closed(self):
        return self.dry.value() == 0

    def poll_ac(self):
        """Call often; updates ac_hz once per second. LTV-814 gives 2 pulses per mains cycle."""
        now = time.ticks_ms()
        dt = time.ticks_diff(now, self.t_ac)
        if dt >= 1000:
            n = self.ac_count
            self.ac_count = 0
            self.t_ac = now
            self.ac_hz = n * 1000 / dt / 2
        return self.ac_hz

    def ac_present(self):
        # With no AC the optocoupler output just sits high, so a steady stream of pulses means AC is there.
        # Don't insist on a clean 50/60 Hz count: a generator's distorted waveform can add or drop pulses.
        return self.ac_hz >= 20

    def vbat(self, cal):
        s = 0
        for _ in range(8):
            s += self.adc_v.read_uv()
        return s / 8 / 1e6 * VBAT_DIV * cal / 1000


class Radio:
    """CC1101 + RMT transmitter. db = the active profile's learned/generated codes (load/save are supplied by the app)."""
    def __init__(self, load, save):
        self.load, self.save = load, save
        self.db = load("codes", {})
        self.dev = None
        self.rmt = None
        self.t_busy = 0
        try:
            import cc1101
            self.dev = cc1101.CC1101(**RF_PINS)
            if self.dev.ok:
                import esp32
                self.rmt = esp32.RMT(0, pin=Pin(RF_PINS['gdo0']), clock_div=80, idle_level=False)   # 1 us ticks
        except Exception as e:
            print("radio init", e)

    def ok(self):
        return bool(self.dev and self.dev.ok and self.rmt)

    def code(self, name):
        act = self.db.get("active", {})
        if name == "BOTH":          # ON and OFF pressed together (WEN pairing)
            s, t = act.get("START"), act.get("STOP")
            if not (s and t):
                return None
            try:
                return P.combine(s, t)
            except ValueError:
                return None
        return act.get(name)

    def ready(self):
        return bool(self.code("START") and self.code("STOP"))

    def press(self, name, ms):
        """Transmit the code for about ms milliseconds (non-blocking)."""
        c = self.code(name)
        if not (self.ok() and c):
            return False
        bits_us = sum((c['short'] + c['long']) for _ in c['bits']) + c['trailer'] + c['gap']
        frames = max(3, int(ms * 1000 / max(bits_us, 1)) + 1)
        durs = P.build_pulses(c, frames)
        self.dev.tx()
        self.rmt.write_pulses(durs, 1)
        self.t_busy = time.ticks_add(time.ticks_ms(), sum(durs) // 1000 + 20)
        return True

    def poll(self):
        if self.t_busy and time.ticks_diff(time.ticks_ms(), self.t_busy) >= 0:
            self.t_busy = 0
            try:
                self.rmt.wait_done(timeout=50)
            except Exception:
                pass
            self.dev.idle()

    def capture(self, ms=1500, max_edges=3000, feed=None):
        """Blocking capture of demodulated GDO2 data. Returns list of (level, dur_us)."""
        if not self.ok():
            return []
        self.dev.rx()
        time.sleep_ms(5)
        pin = self.dev.gdo2
        val = pin.value
        tus = time.ticks_us
        tdiff = time.ticks_diff
        out = []
        last = val()
        t_last = tus()
        t_end = time.ticks_add(time.ticks_ms(), ms)
        k = 0
        while len(out) < max_edges:
            v = val()
            if v != last:
                t = tus()
                out.append((last, tdiff(t, t_last)))
                t_last = t
                last = v
            k += 1
            if k & 1023 == 0:
                if time.ticks_diff(time.ticks_ms(), t_end) >= 0:
                    break
                if feed:
                    feed()
        self.dev.idle()
        return out

    # ---- learning / identity management
    def learn(self, name, pulses):
        c = P.analyze(pulses)
        if not c or c['repeats'] < 2:
            return None
        self.db.setdefault("learned", {}).setdefault(name, [])
        lst = self.db["learned"][name]
        lst.append(c)
        del lst[:-2]
        return c

    def verdict(self, name):
        lst = self.db.get("learned", {}).get(name, [])
        if len(lst) < 2:
            return "need 2 presses"
        return P.classify_presses(lst[0], lst[1])

    def use_clone(self):
        L = self.db.get("learned", {})
        if not (L.get("START") and L.get("STOP")):
            return "learn START and STOP first"
        if self.verdict("START") != "fixed" or self.verdict("STOP") != "fixed":
            return "rolling/unstable - relearn or use a 1527 fob"
        self.db["active"] = {"START": L["START"][-1], "STOP": L["STOP"][-1]}
        self.db["mode"] = "CLONE"
        self.save("codes", self.db)
        return "cloned your remote"

    def use_new_id(self):
        L = self.db.get("learned", {})
        if not (L.get("START") and L.get("STOP")):
            return "learn START and STOP first"
        if self.verdict("START") != "fixed" or self.verdict("STOP") != "fixed":
            return "rolling/unstable - relearn or use a 1527 fob"
        import os
        rnd = lambda n: int.from_bytes(os.urandom((n + 7) // 8), "big") & ((1 << n) - 1)
        s, t = P.new_identity(L["START"][-1], L["STOP"][-1], rnd)
        self.db["active"] = {"START": s, "STOP": t}
        self.db["mode"] = "NEWID"
        self.save("codes", self.db)
        return "new remote ID made - pair it"

    def make_no_fob(self, make="pred"):
        """New remote ID with the make's known button values (Predator or WEN): no fob needed, pair it once."""
        import os
        if make not in P.NOFOB:
            return "no known codes for this make"
        rnd = lambda n: int.from_bytes(os.urandom((n + 7) // 8), "big") & ((1 << n) - 1)
        s, t = P.make_codes(rnd, P.NOFOB[make])
        self.db.clear()
        self.db["learned"] = {"START": [s, dict(s)], "STOP": [t, dict(t)]}
        self.db["active"] = {"START": s, "STOP": t}
        self.db["mode"] = "NEWID"
        self.save("codes", self.db)
        return "codes made - pair it"

    def erase(self):
        self.db.clear()            # in place: the dict belongs to the active generator profile
        self.save("codes", self.db)

    def info(self):
        if not self.ok():
            return "RF: no CC1101"
        m = self.db.get("mode", "-")
        c = self.code("START")
        return "RF %s %s" % (m, P.describe(c) if c else "no code")


class Encoder:
    TABLE = (0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0)

    def __init__(self):
        self.a = Pin(PIN_ENC_A, Pin.IN, Pin.PULL_UP)
        self.b = Pin(PIN_ENC_B, Pin.IN, Pin.PULL_UP)
        self.st = (self.a.value() << 1) | self.b.value()
        self.acc = 0
        self.pos = 0
        _irq(self.a, self._cb, Pin.IRQ_RISING | Pin.IRQ_FALLING)
        _irq(self.b, self._cb, Pin.IRQ_RISING | Pin.IRQ_FALLING)

    def _cb(self, _p):
        s = (self.a.value() << 1) | self.b.value()
        self.acc += self.TABLE[(self.st << 2) | s]
        self.st = s
        if s == 3:
            if self.acc >= 2:
                self.pos += 1
            elif self.acc <= -2:
                self.pos -= 1
            self.acc = 0

    def take(self):
        p = self.pos
        self.pos = 0
        return p


class Button:
    """Push switch read by interrupt, so a quick press is never missed while the main loop is busy
    (drawing the screen, serving a web page). Debounced 30 ms on both edges. poll() returns
    "click" on release, or "long" once when held for long_s seconds."""
    DEB = 30

    def __init__(self, pin, long_s=1.0):
        self.p = Pin(pin, Pin.IN, Pin.PULL_UP)
        self.long_ms = int(long_s * 1000)
        self.down = False
        self.t_down = 0
        self.t_edge = time.ticks_ms()
        self.clicks = 0
        self.long_fired = False
        _irq(self.p, self._edge, Pin.IRQ_FALLING | Pin.IRQ_RISING)

    def _edge(self, _p):
        t = time.ticks_ms()
        if time.ticks_diff(t, self.t_edge) < self.DEB:
            return
        v = self.p.value()
        if v == 0 and not self.down:
            self.down = True; self.t_down = t; self.t_edge = t; self.long_fired = False
        elif v == 1 and self.down:
            self.down = False; self.t_edge = t
            if not self.long_fired:
                self.clicks += 1

    def poll(self, now=None):
        t = time.ticks_ms()
        v = self.p.value()
        # catch up if an edge was lost: state settled for longer than the debounce time
        if time.ticks_diff(t, self.t_edge) >= self.DEB * 2:
            if v == 0 and not self.down:
                self.down = True; self.t_down = t; self.t_edge = t; self.long_fired = False
            elif v == 1 and self.down:
                self.down = False; self.t_edge = t
                if not self.long_fired:
                    self.clicks += 1
        if self.down and not self.long_fired and time.ticks_diff(t, self.t_down) >= self.long_ms:
            self.long_fired = True
            return "long"
        if self.clicks:
            self.clicks -= 1
            return "click"
        return None


class Display(framebuf.FrameBuffer):
    W, H = 128, 64

    def __init__(self, addr=0x3C, flip=True):        # 1.3" SH1106 module only (1.1.0)
        self.buf = bytearray(self.W * self.H // 8)
        super().__init__(self.buf, self.W, self.H, framebuf.MONO_VLSB)
        self.i2c = None
        self.freq = 0
        self.sent = [None] * 8
        self.t_fail = time.ticks_ms()
        self.addr = addr
        self.flip = bool(flip)
        self.col_off = 2                 # SH1106: 132-column RAM, the 128 visible columns start at 2
        self.ok = False
        self.on = True
        try:
            self.init()
            self.ok = True
        except OSError:
            self.ok = False

    def cmd(self, *c):
        for b in c:
            self.i2c.writeto(self.addr, bytes((0x80, b)))

    def _open_bus(self):
        """Pick the fastest bit-banged I2C speed that carries a long write reliably. The ESP32-S3's hardware
        I2C dropped every multi-byte write to some 1.3" modules; SoftI2C at a lower speed works."""
        # test with real picture-data writes (0x40 + 32 bytes, all-on and all-off patterns): on this board
        # command writes got through at speeds where data writes did not
        tests = [b"\x40" + bytes([v] * 32) for v in (0xFF, 0x00, 0xAA, 0x55)] * 4
        for f in (200000, 100000, 50000, 20000, 10000):
            bus = SoftI2C(scl=Pin(PIN_SCL), sda=Pin(PIN_SDA), freq=f)
            try:
                bus.scan()
                found = bus.scan()
                for a in (self.addr, 0x3C, 0x3D):
                    if a in found:
                        self.addr = a
                        break
                for t in tests:
                    bus.writeto(self.addr, t)
                self.i2c, self.freq = bus, f
                return
            except OSError:
                pass
        raise OSError(19)

    def init(self):
        self._open_bus()
        self.sent = [None] * 8
        found = self.i2c.scan()
        for a in (self.addr, 0x3C, 0x3D):    # modules ship at 0x3C (0x78) or 0x3D (0x7A)
            if a in found:
                self.addr = a
                break
        self.cmd(0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40)
        self.cmd(0xAD, 0x8B)             # SH1106 charge pump on
        self.cmd(*self._orient())
        self.cmd(0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF if getattr(self, "on", True) else 0xAE)

    def _orient(self):
        # A1/C8 = upright with the module's pins at the top; A0/C0 turns the picture 180 deg (pins at the bottom)
        return (0xA0, 0xC0) if self.flip else (0xA1, 0xC8)

    def set_flip(self, flip):
        flip = bool(flip)
        if flip != self.flip:
            self.flip = flip
            if self.ok:
                try:
                    self.cmd(*self._orient())
                except OSError:
                    pass

    def power(self, on):
        if on != self.on and self.ok:
            try:
                self.cmd(0xAF if on else 0xAE)
            except OSError:
                pass
        self.on = on

    def show(self):
        if not self.ok:
            # no display, or it dropped out: try again every 2 s (plugged in late, loose lead, glitch)
            if time.ticks_diff(time.ticks_ms(), self.t_fail) < 2000:
                return
            try:
                self.init()
                self.ok = True
            except OSError:
                self.t_fail = time.ticks_ms()
                return
        try:
            for page in range(8):
                row = bytes(self.buf[page * 128:(page + 1) * 128])
                if row == self.sent[page]:
                    continue                    # only send pages that changed: keeps the loop quick at low I2C speeds
                self.cmd(0xB0 | page, 0x00 | (self.col_off & 0x0F), 0x10 | (self.col_off >> 4))
                for i in range(0, 128, 32):
                    self.i2c.writeto(self.addr, b"\x40" + row[i:i + 32])
                self.sent[page] = row
        except OSError:
            self.ok = False
            self.t_fail = time.ticks_ms()


