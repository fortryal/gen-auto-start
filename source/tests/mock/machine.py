import sim_env as E
class Pin:
    IN, OUT, PULL_UP, IRQ_RISING, IRQ_FALLING = 0, 1, 2, 4, 8
    def __init__(self, n, mode=0, pull=None, value=None):
        self.n = n.n if isinstance(n, Pin) else n
        if value is not None: E.pins[self.n] = value
    def value(self, v=None):
        if v is None: return E.read_pin(self.n)
        E.write_pin(self.n, v)
    def irq(self, cb, trig, hard=False): E.irqs[self.n] = cb
class I2C:
    def __init__(self, *a, **k): pass
    def writeto(self, addr, data): pass
    def scan(self): return [0x3C]
class SoftI2C(I2C):
    pass
class UART:
    def __init__(self, *a, **k): pass
    def any(self): return len(E.uart_rx)
    def read(self, n=None):
        d = bytes(E.uart_rx); E.uart_rx.clear(); return d
    def write(self, b): E.uart_write(b)
class ADC:
    ATTN_11DB = 3
    def __init__(self, pin, atten=None): self.n = pin.n if isinstance(pin, Pin) else pin
    def read_uv(self):
        if self.n == 9: return int(E.vbat / 23.0588 * 1e6)
        return 1650000
class SPI:
    def __init__(self, *a, **k): self.last = 0
    def write(self, b): E.spi_write(b)
    def write_readinto(self, b, buf):
        buf[0] = 0x0F; buf[1] = 0x14 if b[0] == (0x31 | 0xC0) else 0x00
class WDT:
    def __init__(self, timeout): pass
    def feed(self): pass

PWRON_RESET, SOFT_RESET, WDT_RESET = 1, 5, 3
_cause = PWRON_RESET
_rtcmem = b""
def reset_cause(): return _cause
class RTC:
    def memory(self, d=None):
        global _rtcmem
        if d is None: return _rtcmem
        _rtcmem = bytes(d)
