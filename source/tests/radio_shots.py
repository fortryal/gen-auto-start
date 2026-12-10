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
shots = []
def shot(name):
    app.ui.draw(app.disp, app.clock.now()); img = app.disp.img
    shots.append((name, app.disp.render(4)))   # black screen, white text, inverted header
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
app.web.ip = '192.168.1.50'; app.web.mode = 'STA'
app.rename_profile(0, 'Predator 5000')
step_for(5)
now = app.clock.now
app.ui.event('click', 0)
for _ in range(6): app.ui.event('cw', 0)
app.ui.event('click', 0); shot('1. Radio menu')
app.ui.flash('Hold fob 2x...', now()); shot('2. Learn START chosen')
app.ui.flash('Got it - again', now()); shot('3. First press heard')
app.ui.flash('START: fixed', now()); shot('4. START learned')
for _ in range(2): app.ui.event('cw', 0)
app.ui.flash('cloned your remote'[:16], now()); shot('5. Clone remote')
app.ui.event('cw', 0); app.ui.flash('new remote ID made - pair it'[:16], now()); shot('1. New remote ID')
app.ui.event('cw', 0); app.ui.event('click', 0); shot('2. Pair to gen screen')
app.cfg['web_pin'] = '4821'; app.cfg['ap_pass'] = 'mysecret1'
app.learn_msg = 'STOP: fixed'
A = app.radio.db['active']; app.radio.db['learned'] = {'START': [A['START'], dict(A['START'])], 'STOP': [A['STOP'], dict(A['STOP'])]}
print('verdict', app.radio.verdict('START'))
open('/tmp/web_radio.html', 'wb').write(app.web.route('/radio', {}, app.clock.now(), '', '192.168.4.2')[1])
W, Hh = 384, 192; pad = 14
from PIL import ImageFont
f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 16)
def sheet(items, path):
    n = len(items); cols = min(3, n); rows = (n + cols - 1) // cols
    s = Image.new('RGB', (W * cols + pad * (cols + 1), (Hh + 34) * rows + pad), (255, 255, 255)); dr = ImageDraw.Draw(s)
    for i, (nm, im) in enumerate(items):
        x = pad + (i % cols) * (W + pad); y = pad + (i // cols) * (Hh + 34)
        dr.text((x, y), nm, fill=(40, 40, 40), font=f); s.paste(im.resize((W, Hh), Image.NEAREST), (x, y + 24))
    s.save(path)
sheet(shots[:5], '/tmp/radio_learn.png'); sheet(shots[5:], '/tmp/radio_pair.png'); print(len(shots))
