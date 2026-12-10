import sys, os, json, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
import numpy as np
from PIL import Image, ImageDraw
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
mt = importlib.util.module_from_spec(spec); spec.loader.exec_module(mt); sys.modules['time'] = mt
os.chdir('/tmp/gas2sim') if os.path.isdir('/tmp/gas2sim') else (os.makedirs('/tmp/gas2sim'), os.chdir('/tmp/gas2sim'))
for f in os.listdir('.'): os.remove(f)
import rf_proto as P
ID = '10110010011101001101'
code = lambda b: dict(bits=b, nbits=24, repeats=5, short=330, long=990, trailer=330, gap=10230, variants=1)
json.dump({'active': 0, 'list': [{'name': 'Generator 1', 'rf': {'active': {'START': code(ID + '0001'), 'STOP': code(ID + '0010')}, 'mode': 'CLONE'}, 'cfg': {}}]}, open('profiles.json', 'w'))
import sim_env as E
import main as M
app = M.App()
def shot(name):
    app.ui.draw(app.disp, app.clock.now()); img = app.disp.img
    big = np.kron(img, np.ones((4, 4), np.uint8)) * 255
    shots.append((name, Image.fromarray(np.stack([big * 0.35, big * 0.8, big], -1).astype(np.uint8))))
seen = 0; starts = []
def step_for(sec, dt=100):
    global seen
    end = E.t_ms[0] + sec * 1000
    while E.t_ms[0] < end:
        app.step()
        while seen < len(E.rf_frames):            # generator receiver model
            t, bits = E.rf_frames[seen]; seen += 1
            if bits == ID + '0001':
                starts.append(t)
                if len([s for s in starts if t - s < 4]) >= 2 and not E.gen_running[0]: E.start_marks.append(t + 4)
            elif bits == ID + '0010':
                E.gen_running[0] = False
        if E.start_marks and E.t_ms[0] / 1000 >= E.start_marks[0]:
            E.gen_running[0] = True; E.start_marks.pop(0)
        if E.gen_running[0] and 4 in E.irqs:      # LTV-814: 120 pulses/s at 60 Hz
            n = int(120 * dt / 1000)
            for k in range(n):                    # spread the edges over the step (the firmware debounces at 4 ms)
                E.t_ms[0] += dt // n if k else 0
                E.irqs[4](None)
            E.t_ms[0] -= (dt // n) * (n - 1) if n else 0
        E.t_ms[0] += dt
# ---- web screenshots for the user manual (phone width) ----
app.web.ip = '192.168.4.1'; app.web.mode = 'AP'
app.cfg['ap_pass'] = 'secret12'; app.cfg['web_pin'] = '4821'
app.rename_profile(0, 'Predator 5000')
c0 = app.radio.db['active']
app.radio.db['learned'] = {'START': [dict(c0['START']), dict(c0['START'])], 'STOP': [dict(c0['STOP']), dict(c0['STOP'])]}
app.save_profiles()
step_for(5)
OWN = '192.168.4.2'
def page(path, q=None):
    return app.web.route(path, q or {}, app.clock.now(), '', OWN)[1].decode()
pages = {}
app.add_profile('WEN DF452iX', 2); app.select_profile(0)
app.learn_msg = 'STOP: fixed'
pages['radio'] = page('/radio')
app.radio.use_new_id(); app.learn_msg = 'new remote ID made - pair it'
pages['pair'] = page('/radio')
app.radio.use_clone()
E.dry_closed[0] = True; step_for(40); step_for(30)
pages['status'] = page('/')
for k, v in pages.items(): open('/tmp/web_%s.html' % k, 'w').write(v)
print('state', app.ctl.state)
