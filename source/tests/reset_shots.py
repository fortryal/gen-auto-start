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
step_for(3)
u = app.ui
u.event('click', 0)
for _ in range(7): u.event('cw', 0)
u.event('click', 0); u.event('cw', 0); shot('1. Menu > Reset...')
u.event('click', 0); u.code['code'] = '472'; shot('2. Code shown')
for ch in '47':
    for _ in range(int(ch)): u.event('cw', 0)
    u.event('click', 0)
u.event('cw', 0); shot('3. Dialling the code')
W, Hh = 384, 192; pad = 14
from PIL import ImageFont
f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 16)
s = Image.new('RGB', (W * 3 + pad * 4, Hh + 34 + pad), (255, 255, 255)); dr = ImageDraw.Draw(s)
for i, (nm, im) in enumerate(shots):
    x = pad + i * (W + pad); dr.text((x, pad), nm, fill=(40, 40, 40), font=f); s.paste(im.resize((W, Hh), Image.NEAREST), (x, pad + 24))
s.save('/tmp/reset_panel.png'); print(len(shots))
