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
        self.release_log = []
        self.ignore_stop = False  # True: STOP presses do nothing (a stuck receiver)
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
                elif name == 'STOP' and self.running and not self.ignore_stop:
                    self.stop_at = self.now + 3
        if not state and self.btn[name]:
            self.release_log.append((round(self.now, 2), name))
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
    cfg = G.default_config(); cfg.update(OLD); cfg['ex_int_m'] = 210; cfg.update(cfg_over or {})   # timer tests use a 3 h 30 interval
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


# The timing tests below were written for the 1.0.0 defaults; they set those values explicitly so the arithmetic
# in each check still holds. The 1.1.0 defaults are checked on their own further down.
OLD = {'req_on_s': 30, 'req_off_s': 60, 'min_run_m': 30, 'retry_wait_s': 60, 'run_conf_s': 5,
       'start_wait_s': 45, 'stop_wait_s': 45}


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
runs = [l for l in logs if 'Running (exercise run)' in l[1]]
check(len(runs) == 2 and abs(runs[0][0] - 12600) < 30, f'exercise runs at 3h30: {runs}')
stops = [l for l in logs if 'exercise run done' in l[1]]
check(len(stops) == 2 and 290 < stops[0][0] - runs[0][0] < 320, 'exercise run ~5 min')

# 4. exercise timer resets when gen ran for demand
req = lambda t: 3600 <= t < 3700
ctl, gen, logs, states = sim(duration=6 * 3600, dt=0.5, request=req)
ex = [l for l in logs if l[1] == 'Starting (exercise run)']
# demand run ends ~3600+30+min_run(1800)= ~5450 -> next exercise ~5450+12600 = ~18050
check(len(ex) == 1 and 17900 < ex[0][0] < 18200, f'exercise rescheduled after demand run: {ex}')

# 5. start failure: exactly 3 attempts, messages 1/3 2/3 3/3, then FAULT and no more tries (even hours later)
g = GenModel(); g.fail_starts = 99
req = lambda t: t >= 100
ctl, gen, logs, states = sim(duration=6 * 3600, request=req, gen=g, dt=0.5, cfg_over={'ex_en': 1})
tries = [l[1] for l in logs if l[1].startswith('Starting') or l[1].startswith('Trying to start')]
fails = [l[1] for l in logs if "idn't start" in l[1]]
check(tries == ['Starting (inverter asked for power)', 'Trying to start again (2 of 3)', 'Trying to start again (3 of 3)'], f'3 numbered tries: {tries}')
check(fails == ["Didn't start, trying again in 60s", "Didn't start, trying again in 60s", "Alarm: didn't start after 3 tries"], f'numbered failures: {fails}')
starts = [p for p in gen.press_log if p[1] == 'START']
check(len(starts) == 6 and ctl.state == G.FAULT and ctl.alarm and ctl.stats['starts_fail'] == 3, f'stops after 3 tries (6 presses), stays FAULT: {len(starts)} {names(states)[-1:]}')
# clear fault -> tries again from 1/3
ctl.cmd('clear'); ctl.tick(6 * 3600 + 1, True, False); ctl.tick(6 * 3600 + 2, True, False)
check(ctl.state == G.START_PRESS and ctl.msg == 'Starting (inverter asked for power)', f'clear fault restarts count: {ctl.msg}')

# 6. generator stopped manually by user while demand -> restart once
req = lambda t: t >= 100
ev = {1000: lambda g: setattr(g, 'running', False)}
ctl, gen, logs, states = sim(duration=1500, request=req, events=ev, cfg_over={'ex_en': 0})
check(any('starting it again' in l[1] for l in logs) and gen.running, 'unexpected stop -> restart')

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
check(G.sanitize_config({'mode': 'X', 'start_ms': 99999})['start_ms'] == 5000, 'sanitize')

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
check(G.default_config()['ex_int_m'] == 540, 'Exer every default 9 h (Predator receiver sleeps after 12 h)')

# ---------------------------------------------------------------- 1.1.0 behaviour
d = G.default_config()
check((d['req_on_s'], d['req_off_s'], d['min_run_m'], d['max_run_m'], d['run_conf_s'], d['off_conf_s'], d['tries'],
       d['retry_wait_s'], d['ex_run_m'], d['ex_boot_m'], d['mode'], d['beep_start'], d['beep_alarm'])
      == (10, 10, 5, 0, 10, 10, 3, 20, 5, 10, 'AUTO', 1, 1), '1.1.0 factory defaults')
check('oled' not in d and 'press_ms' not in d and 'pair_sig' not in d and 'buzzer' not in d, 'removed settings are gone')

# 15. MANUAL: no exercise runs at all
ctl, gen, logs, states = sim(duration=4 * 3600, dt=0.5, cfg_over={'mode': 'MANUAL', 'ex_int_m': 60})
check(not gen.press_log, 'MANUAL mode never runs an exercise')

# 16. switching to MANUAL during a demand run keeps it running until Stop
cfg = G.default_config(); cfg.update(OLD); cfg['ex_en'] = 0
g = GenModel(); lg = []
c = G.Controller(cfg, g.output, log=lambda m: lg.append(m), now=0.0)
t = 0.0
while t < 6000:
    g.tick(t)
    if t == 1000: cfg['mode'] = 'MANUAL'
    if t == 5000: c.cmd('stop')
    c.tick(t, 100 <= t < 1100, g.running)
    t += 0.5
stops = [p for p in g.press_log if p[1] == 'STOP']
check(len(stops) == 1 and stops[0][0] >= 5000 and not g.running, f'MANUAL keeps a demand run going until Stop: {stops}')

# 17. stop retries use Tries, then FAULT "didn't stop"
g = GenModel(); g.ignore_stop = True
ctl, gen, logs, states = sim(duration=2000, gen=g, cmds={10: 'start', 200: 'stop'}, cfg_over={'mode': 'MANUAL', 'ex_en': 0, 'tries': 2})
stops = [p for p in gen.press_log if p[1] == 'STOP']
check(len(stops) == 2 and ctl.state == G.FAULT and ctl.fault_kind == 'stop' and "didn't stop after 2 tries" in ctl.fault_msg,
      f'2 stop tries then fault: {len(stops)} {ctl.fault_msg}')

# 18. Tries applies to starts too
g = GenModel(); g.fail_starts = 99
ctl, gen, logs, states = sim(duration=3000, gen=g, cmds={10: 'start'}, cfg_over={'mode': 'MANUAL', 'ex_en': 0, 'tries': 2})
check([l[1] for l in logs if l[1].startswith('Starting') or l[1].startswith('Trying to start')] == ['Starting (you asked)', 'Trying to start again (2 of 2)']
      and ctl.state == G.FAULT, 'start tries follow Tries')

# 19. off check: a 5 s dropout is not a stall; a 15 s one is
for drop, want in ((5, False), (15, True)):
    ev = {600: lambda g: setattr(g, 'running', False), 600 + drop: lambda g: setattr(g, 'running', True)}
    ctl, gen, logs, states = sim(duration=1000, request=lambda t: t >= 100, events=ev, cfg_over={'ex_en': 0, 'off_conf_s': 10})
    stalled = ctl.stats['unexpected'] > 0
    check(stalled == want, f'{drop} s dropout counted as stall: {stalled}')

# 20. separate start and stop press lengths
ctl, gen, logs, states = sim(duration=300, dt=0.05, cmds={10: 'start', 150: 'stop'},
                             cfg_over={'mode': 'MANUAL', 'ex_en': 0, 'start_ms': 1500, 'stop_ms': 300, 'start_press': 1, 'stop_press': 1})
on = {n: [t for t, m in gen.press_log if m == n][0] for n in ('START', 'STOP')}
off = {n: [t for t, m in gen.release_log if m == n][0] for n in ('START', 'STOP')}
check(abs(off['START'] - on['START'] - 1.5) < 0.11 and abs(off['STOP'] - on['STOP'] - 0.3) < 0.11,
      f"start held {off['START'] - on['START']:.2f} s, stop held {off['STOP'] - on['STOP']:.2f} s")

# 21. not ready (no generator): never starts
cfg = G.default_config(); cfg['ex_en'] = 1; cfg['ex_int_m'] = 60
g = GenModel(); lg = []
c = G.Controller(cfg, g.output, log=lambda m: lg.append(m), now=0.0); c.ready = False
c.cmd('start')
for k in range(20000):
    c.tick(k * 0.5, True, False)
check(not g.press_log and c.state == G.IDLE and 'No generator set up' in lg, 'no generator: no presses')

# 22. 1.0.0 config converts
old = {"mode": "OFF", "buzzer": 0, "start_tries": 4, "press_ms": 700, "oled": "SH1106", "pair_sig": "START",
       "ex_int_m": 540, "detect": "AC", "web_pin": "0654", "ap_pass": "Idontknow1"}
n = G.sanitize_config(old)
check((n['mode'], n['beep_start'], n['beep_alarm'], n['tries'], n['start_ms'], n['stop_ms'], n['ex_int_m'], n['web_pin'], n['ap_pass'])
      == ('MANUAL', 0, 0, 4, 700, 700, 540, '0654', 'Idontknow1') and 'oled' not in n, f'1.0.0 config converted: {n}')

# 23. generators: empty box, add by make, auto names, 1.0.0 profiles convert
cfg = G.default_config()
pr = G.Profiles(None, cfg)
check(pr.count() == 0 and pr.cur() is None and pr.index() == -1, 'new box has no generators')
pr.add('', 'wen', cfg, use=False)
check(pr.count() == 1 and pr.index() == 0 and pr.cur()['name'] == 'WEN 1' and cfg['start_wait_s'] == 120, 'first generator is used, WEN settings')
pr.add('', 'pred', cfg, use=False)
check(pr.index() == 0 and pr.names() == ['WEN 1', 'Predator 1'], 'second not used unless asked')
pr.add('', 'pred', cfg, use=True)
check(pr.cur()['name'] == 'Predator 2' and cfg['start_press'] == 2, 'auto name Predator 2, used')
oldp = {"active": 1, "list": [{"name": "Pred 5000 CID", "rf": {"mode": "CLONE"}, "cfg": {"start_press": 2, "press_ms": 600, "pair_sig": "START", "start_tries": 3}},
                              {"name": "WEN DF452iX UID", "rf": {}, "cfg": {"start_press": 1, "press_ms": 500, "pair_sig": "ON+OFF", "start_wait_s": 120}}]}
pr = G.Profiles(oldp, cfg)
check([p['make'] for p in pr.d['list']] == ['pred', 'wen'] and pr.d['list'][0]['cfg']['start_ms'] == 600
      and pr.d['list'][0]['cfg']['stop_ms'] == 600 and set(pr.d['list'][0]['cfg']) == set(G.PROFILE_KEYS), '1.0.0 profiles convert')
# 24. chart history: minute, hour and day points
h = G.History()
for k in range(3600):
    h.add(60 if 600 < k < 1200 else 0)
check(len(h.get('m')) == 60 and len(h.get('h')) == 60 and len(h.get('d')) == 4, 'history sizes after 1 h')
check(h.get('h')[10] == [0, 59.0, 60] and h.get('h')[15] == [60, 60.0, 60], 'hour points keep lowest, average, highest')
for k in range(900 * 100):
    h.add(12.5)
check(len(h.get('d')) == 96 and len(G.History({'d': h.pts['d']}).get('d')) == 96, 'day keeps 96 points, reloads from file')
print('\nALL PASS' if not FAILED else '\nSOME FAILED')
