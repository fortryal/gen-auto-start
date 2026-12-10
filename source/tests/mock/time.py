import sim_env as E
def ticks_ms(): return E.t_ms[0]
def ticks_us(): return E.t_ms[0] * 1000
def ticks_diff(a, b): return a - b
def ticks_add(a, b): return a + b
def sleep_ms(ms): E.t_ms[0] += ms
def sleep_us(us): pass
def time(): return E.t_ms[0] / 1000
