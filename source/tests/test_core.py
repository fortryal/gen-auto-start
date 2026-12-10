"""Desktop simulation of the controller against a model of the Predator remote + SP6548 dry contact."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'firmware'))
import gas_core as G


class GenModel:
    """Predator remote behaviour: '2x' pressed twice within ~4 s -> starts after 4 s cranking.
    OFF pressed -> stops after 3 s. Optional: remote asleep (ignores everything), fuel runs out."""
    def __init__(self):
        self.running = False
        self.asleep = False
        self.start_presses = []
        self.start_at = None
        self.stop_at = None
        self.btn = {'START': False, 'STOP': False, 'AUX': False}
        self.press_log = []
        self.fail_starts = 0      # number of upcoming start attempts that fail
        self.idle_since = 0.0
        self.sleep_after = None   # seconds idle -> remote sleeps
        self.now = 0.0

    def output(self, name, state):
        if state and not self.btn[name]:
            self.press_log.append((round(self.now, 2), name))
            if not self.asleep:
                if name == 'START':
                    self.start_presses = [t for t in self.start_presses if self.now - t < 4.0] + [self.now]
                    if len(self.start_presses) >= 2 and not self.running and self.start_at is None:
                        if self.fail_starts > 0:
                            self.fail_starts -= 1
                        else:
                            self.start_at = self.now + 4
                        self.start_presses = []
                elif name == 'STOP' and self.running:
                    self.stop_at = self.now + 3
        self.btn[name] = state

    def tick(self, now):
        self.now = now
        if self.start_at is not None and now >= self.start_at:
            self.running = True; self.start_at = None
        if self.stop_at is not None and now >= self.stop_at:
            self.running = False; self.stop_at = None; self.idle_since = now
        if self.running:
            self.idle_since = now
        if self.sleep_after and not self.running and now - self.idle_since > self.sleep_after:
            self.asleep = True


def sim(cfg_over=None, duration=3600, dt=0.25, request=lambda t: False, gen=None, events=None, cmds=None):
    cfg = G.default_config(); cfg['ex_int_m'] = 210; cfg.update(cfg_over or {})   # timer tests use a 3 h 30 interval
    gen = gen or GenModel()
    logs = []
    now = 0.0
    ctl = G.Controller(cfg, gen.output, log=lambda m: logs.append((round(now), m)), now=0.0)
    cmds = dict(cmds or {})
    states = []
    while now <= duration:
        gen.tick(now)
        if events:
            for t in list(events):
                if now >= t:
                    events.pop(t)(gen)
        for t in list(cmds):
            if now >= t:
                ctl.cmd(cmds.pop(t))
        sense = gen.running
        ctl.tick(now, request(now), sense)
        if not states or states[-1][1] != ctl.state:
            states.append((round(now), ctl.state))
        now += dt
    return ctl, gen, logs, states


def names(states):
    return [G.STATE_NAMES[s] for _, s in states]


def check(cond, msg):
    print(('PASS ' if cond else 'FAIL ') + msg)
    if not cond:
        global FAILED
        FAILED = True


FAILED = False

# 1. demand start, min run, stop after request clears
req = lambda t: 600 <= t < 1200
ctl, gen, logs, states = sim(duration=5000, request=req, cfg_over={'ex_en': 0})
starts = [p for p in gen.press_log if p[1] == 'START']; stops = [p for p in gen.press_log if p[1] == 'STOP']
check(len(starts) == 2 and 629 < starts[0][0] < 632, f'demand start after 30 s delay, 2 presses: {starts}')
check(len(stops) == 1, f'one stop press: {stops}')
# request ends 1200 (+60 s delay) but min run 30 min from ~640 -> stop ~2440
check(2430 < stops[0][0] < 2460, f'stop honours 30-min min run: {stops[0][0]}')
check(not gen.running and ctl.state == G.IDLE and ctl.stats['starts_ok'] == 1, 'ends idle, 1 good start')

# 2. long demand: stop after request clears + delay
req = lambda t: 100 <= t < 4000
ctl, gen, logs, states = sim(duration=6000, request=req, cfg_over={'ex_en': 0})
stops = [p for p in gen.press_log if p[1] == 'STOP']
check(len(stops) == 1 and 4060 <= stops[0][0] < 4075, f'stop 60 s after request clears: {stops}')

# 3. exercise timer: every 210 min, run 5 min
ctl, gen, logs, states = sim(duration=3 * 3600 * 3, dt=0.5, cfg_over={'ex_int_m': 210})
runs = [l for l in logs if 'Running (exercise)' in l[1]]
check(len(runs) == 2 and abs(runs[0][0] - 12600) < 30, f'exercise runs at 3h30: {runs}')
stops = [l for l in logs if 'exercise done' in l[1]]
check(len(stops) == 2 and 290 < stops[0][0] - runs[0][0] < 320, 'exercise run ~5 min')

# 4. exercise timer resets when gen ran for demand
req = lambda t: 3600 <= t < 3700
ctl, gen, logs, states = sim(duration=6 * 3600, dt=0.5, request=req)
ex = [l for l in logs if l[1].startswith('Start try') and '(exercise)' in l[1]]
# demand run ends ~3600+30+min_run(1800)= ~5450 -> next exercise ~5450+12600 = ~18050
check(len(ex) == 1 and 17900 < ex[0][0] < 18200, f'exercise rescheduled after demand run: {ex}')

# 5. start failure: exactly 3 attempts, messages 1/3 2/3 3/3, then FAULT and no more tries (even hours later)
g = GenModel(); g.fail_starts = 99
req = lambda t: t >= 100
ctl, gen, logs, states = sim(duration=6 * 3600, request=req, gen=g, dt=0.5, cfg_over={'ex_en': 1})
tries = [l[1] for l in logs if l[1].startswith('Start try')]
fails = [l[1] for l in logs if 'failed' in l[1]]
check(tries == ['Start try 1/3 (demand)', 'Start try 2/3 (demand)', 'Start try 3/3 (demand)'], f'3 numbered tries: {tries}')
check(fails == ['Try 1/3 failed, next in 60s', 'Try 2/3 failed, next in 60s', 'FAULT: Try 3/3 failed. No more tries'], f'numbered failures: {fails}')
starts = [p for p in gen.press_log if p[1] == 'START']
check(len(starts) == 6 and ctl.state == G.FAULT and ctl.alarm and ctl.stats['starts_fail'] == 3, f'stops after 3 tries (6 presses), stays FAULT: {len(starts)} {names(states)[-1:]}')
# clear fault -> tries again from 1/3
ctl.cmd('clear'); ctl.tick(6 * 3600 + 1, True, False); ctl.tick(6 * 3600 + 2, True, False)
check(ctl.state == G.START_PRESS and ctl.msg == 'Start try 1/3 (demand)', f'clear fault restarts count: {ctl.msg}')

# 6. generator stopped manually by user while demand -> restart once
req = lambda t: t >= 100
ev = {1000: lambda g: setattr(g, 'running', False)}
ctl, gen, logs, states = sim(duration=1500, request=req, events=ev, cfg_over={'ex_en': 0})
check(any('restarting' in l[1] for l in logs) and gen.running, 'unexpected stop -> restart')

# 7. user starts gen externally -> EXT_RUN, no stop presses; exercise timer resets
def ext_start(g): g.running = True
def ext_stop(g): g.running = False
ctl, gen, logs, states = sim(duration=3000, events={500: ext_start, 1500: ext_stop})
check('RUN (EXT)' in names(states) and not [p for p in gen.press_log if p[1] == 'STOP'], 'external run observed, not stopped')

# 8. remote asleep -> start fails -> fault (no auto exercise loop spam)
g = GenModel(); g.asleep = True
ctl, gen, logs, states = sim(duration=13000, gen=g, dt=0.5, cfg_over={})
check(ctl.state == G.FAULT and ctl.alarm, 'asleep remote -> fault + alarm')

# 9. manual start / stop commands in MANUAL mode
ctl, gen, logs, states = sim(duration=600, cmds={10: 'start', 300: 'stop'}, cfg_over={'mode': 'MANUAL', 'ex_en': 0})
check(ctl.stats['starts_ok'] == 1 and not gen.running and ctl.state == G.IDLE, f'manual start/stop: {names(states)}')

# 10. AUTO ignores request in MANUAL mode
ctl, gen, logs, states = sim(duration=600, request=lambda t: True, cfg_over={'mode': 'MANUAL', 'ex_en': 0})
check(not gen.press_log, 'MANUAL mode ignores dry contact')

# 11. request flicker shorter than start delay ignored
ctl, gen, logs, states = sim(duration=600, request=lambda t: 100 <= t < 120, cfg_over={'ex_en': 0})
check(not gen.press_log, '20 s flicker ignored')

# 12. BLIND detection mode
ctl, gen, logs, states = sim(duration=4000, request=lambda t: 100 <= t < 200, cfg_over={'ex_en': 0, 'detect': 'BLIND'})
check(ctl.stats['starts_ok'] == 1 and not gen.running and ctl.state == G.IDLE, f'blind mode start/stop: {names(states)}')

# 13. press timing: 2 presses 0.5 s long, 1.5 s apart
ctl, gen, logs, states = sim(duration=200, cmds={10: 'start'}, cfg_over={'mode': 'MANUAL', 'ex_en': 0}, dt=0.05)
st = [p[0] for p in gen.press_log if p[1] == 'START']
check(len(st) == 2 and abs(st[1] - st[0] - 2.0) < 0.11, f'press spacing {st}')

# settings helpers
cfg = G.default_config()
G.adjust(cfg, 'mode', 1); G.adjust(cfg, 'ex_int_m', 100)
check(cfg['mode'] == 'MANUAL' and cfg['ex_int_m'] == 690, 'adjust clamps / cycles')
check(G.sanitize_config({'mode': 'X', 'press_ms': 99999})['press_ms'] == 3000, 'sanitize')

# 14. exercise timer across boots
cfg = G.default_config()
full = cfg['ex_int_m'] * 60
check(G.boot_since_run(cfg) == full - 600, 'power-up: first exercise 10 min after boot')
check(G.boot_since_run(cfg, 5000) == 5000, 'soft/WDT reset: saved time restored')
check(G.boot_since_run(cfg, 10 ** 9) == full, 'restored time clamped to one interval')
cfg['ex_boot_m'] = 0
check(G.boot_since_run(cfg) == 0, 'ex_boot_m = 0: full interval after power-up')
cfg = G.default_config()
c2 = G.Controller(cfg, lambda n, s: None, now=0.0, since_run=G.boot_since_run(cfg))
check(c2.exercise_left(0.0) == 600, 'controller: exercise due 600 s after power-up')
c3 = G.Controller(cfg, lambda n, s: None, now=0.0)
check(c3.exercise_left(0.0) == full, 'controller default keeps the old behaviour')
check(G.default_config()['ex_int_m'] == 600 and dict(G.TEMPLATES)['Predator']['ex_int_m'] == 600, 'Exer every default 10 h (Predator controller sleeps after 12 h)')
print('\nALL PASS' if not FAILED else '\nSOME FAILED')
