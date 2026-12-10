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
print('radio:', app.radio.info(), '| web:', app.web.mode)
shots = []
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
step_for(15); shot('status_idle')
E.dry_closed[0] = True; step_for(60); shot('running_via_radio')
print('RF frames sent:', [(round(t, 1), b[-4:] if b else None) for t, b in E.rf_frames])
print('state', M.G.STATE_NAMES[app.ctl.state], 'gen', E.gen_running[0])
app.ui.event('click', 0)
for _ in range(5): app.ui.event('cw', 0)
shot('menu'); app.ui.event('click', 0); shot('radio_menu')
for _ in range(4): app.ui.event('cw', 0)
app.ui.event('click', 0); shot('pair_screen')
app.ui.event('back', 0); app.ui.event('back', 0); app.ui.event('back', 0)
app.ui.page = 3; shot('info')
E.dry_closed[0] = False; step_for(1900, 200)
print('state', M.G.STATE_NAMES[app.ctl.state], 'gen', E.gen_running[0], app.stats)
# web routes
ct, body = app.web.route('/', {}, app.clock.now()); assert b'Generator' in body
ct, body = app.web.route('/cmd', {'c': 'start', 'pin': '1234'}, 1); print('default PIN locked ->', b'Locked' in body and app.ctl.pending is None)
ct, body = app.web.route('/', {}, 1); print('default PIN banner ->', b'factory default' in body)
ct, body = app.web.route('/save', {'pin': '1234', 'web_pin': '4821'}, 1); print('PIN changed ->', app.cfg['web_pin'] == '4821')
ct, body = app.web.route('/cmd', {'c': 'start', 'pin': '0000'}, 1); print('bad pin ->', b'Not logged in' in body)
ct, body = app.web.route('/cmd', {'c': 'ack', 'pin': '4821'}, 1); print('good pin ->', b'OK: ack' in body)
ct, body = app.web.route('/', {}, 1); print('banner gone ->', b'buttons below are locked' not in body)
import main as _M, machine as _mc
print('cold boot exercise in 10 min ->', any('after power-up: next in 10 min' in m for _t, m in app.events) or open('log.txt').read().count('next in 10 min') > 0)
_M.rtc_save(5000); _mc._cause = _mc.WDT_RESET; print('rtc restore after WDT ->', _M.rtc_load() == 5000)
_mc._cause = _mc.PWRON_RESET; print('rtc ignored after power-up ->', _M.rtc_load() is None)
ct, body = app.web.route('/save', {'pin': '4821', 'ex_int_m': '240', 'name': 'Shop gen'}, 1)
print('save ->', body[-120:].decode(errors='ignore')[:60], app.cfg['ex_int_m'], app.cfg['name'])
ct, body = app.web.route('/settings', {}, 1); print('settings page bytes', len(body))
ct, body = app.web.route('/api', {}, 1); d = json.loads(body); print('api keys', sorted(d)[:6], d['state'])
open('/tmp/web_home.html', 'wb').write(app.web.route('/', {}, app.clock.now())[1])
W = 512; Hh = 256
sheet = Image.new('RGB', (W * 3 + 40, (Hh + 30) * 2 + 10), (30, 30, 30)); dr = ImageDraw.Draw(sheet)
for i, (n, im) in enumerate(shots):
    x = 10 + (i % 3) * (W + 10); y = 10 + (i // 3) * (Hh + 30)
    sheet.paste(im, (x, y + 18)); dr.text((x, y + 2), n, fill=(220, 220, 220))
sheet.save('/tmp/screens2.png')
