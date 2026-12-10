pins = {}; irqs = {}; uart_rx = bytearray()
t_ms = [0]; vbat = 51.2
gen_running = [False]; dry_closed = [False]
import gas_core as G, rf_proto as P
press_log = []; start_marks = []; rf_frames = []
def read_pin(n):
    if n == 48: return 0 if dry_closed[0] else 1
    if n == 4: return 1
    return pins.get(n, 1)
def write_pin(n, v):
    pins[n] = v
def spi_write(b): pass
def rmt_tx(durs):
    code = P.analyze([(0, 12000)] + P.to_pulses(durs))
    rf_frames.append((t_ms[0] / 1000, code['bits'] if code else None))
def uart_write(b):
    pass   # no RS-232
