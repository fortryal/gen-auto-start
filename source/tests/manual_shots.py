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
step_for(15); shot('Home: idle, waiting')
E.dry_closed[0] = True; step_for(8); shot('Req:... start delay')
step_for(60); shot('Running')
app.ui.event('click', 0); shot('Menu')
app.ui.event('click', 0); shot('Confirm start')
app.ui.event('back', 0)
app.ui.page = 3; shot('Info page')
app.cfg['web_pin'] = '4821'; app.cfg['ap_pass'] = 'mysecret1'
open('/tmp/web_home.html', 'wb').write(app.web.route('/', {}, app.clock.now(), '', '192.168.4.2')[1])
open('/tmp/web_radio.html', 'wb').write(app.web.route('/radio', {}, app.clock.now(), '', '192.168.4.2')[1])
open('/tmp/web_settings.html', 'wb').write(app.web.route('/settings', {}, app.clock.now(), '', '192.168.4.2')[1])
W, Hh = 384, 192
pad = 14
sheet = Image.new('RGB', (W * 3 + pad * 4, (Hh + 34) * 2 + pad), (255, 255, 255)); dr = ImageDraw.Draw(sheet)
from PIL import ImageFont
try: f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 16)
except Exception: f = None
for i, (n, im) in enumerate(shots):
    im = im.resize((W, Hh), Image.NEAREST)
    x = pad + (i % 3) * (W + pad); y = pad + (i // 3) * (Hh + 34)
    dr.text((x, y), n, fill=(40, 40, 40), font=f)
    sheet.paste(im, (x, y + 24))
sheet.save('/tmp/manual_screens.png'); print('ok', len(shots))
