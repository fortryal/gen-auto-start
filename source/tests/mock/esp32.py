import sim_env as E
class RMT:
    def __init__(self, ch, pin=None, clock_div=80, idle_level=False): pass
    def write_pulses(self, durs, data=True): E.rmt_tx(durs)
    def wait_done(self, timeout=0): return True
