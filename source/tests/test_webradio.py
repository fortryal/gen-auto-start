"""Web Radio page: learn, clone and send from the phone (no OLED needed)."""
import sys, os, json, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
import numpy as np
from PIL import Image, ImageDraw
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
mt = importlib.util.module_from_spec(spec); spec.loader.exec_module(mt); sys.modules['time'] = mt
d = '/tmp/gas_webradio'; os.makedirs(d, exist_ok=True); os.chdir(d)
for f in os.listdir('.'): os.remove(f)
import rf_proto as P
import sim_env as E
import main as M
app = M.App()
R = app.web.route
ok = True
def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name); ok &= bool(cond)
ID = '10110010011101001101'
code = lambda b: dict(bits=b, nbits=24, repeats=5, short=330, long=990, trailer=330, gap=10230, variants=1)
# locked while the PIN is the factory default
_, b = R('/cmd', {'c': 'learn_start', 'pin': '1234'}, 1)
check('learn locked with default PIN', b'Locked' in b and app.pending is None)
R('/save', {'pin': '1234', 'web_pin': '4821'}, 1)
HOME = '192.168.1.50'; OWN = '192.168.4.2'
_, b = R('/', {}, 1, '', HOME); check('status page links to Radio', b"href='/radio'" in b)
_, b = R('/', {}, 1, '', HOME); check('home wifi: login box, no buttons', b'Log in once' in b and b'value=start' not in b)
_, b = R('/radio', {}, 1, '', HOME); check('home wifi: radio page asks to log in', b'Log in once' in b and b'Learn START' not in b)
_, b = R('/settings', {}, 1, '', HOME); check('home wifi: secrets not shown', b"value='4821'" not in b and b'leave blank' in b)
_, b = R('/cmd', {'c': 'learn_start'}, 1, '', HOME); check('home wifi: command refused', b'Not logged in' in b and app.pending is None)
_, b = R('/login', {'pin': '0000'}, 1, '', HOME); check('wrong PIN login refused', b'Wrong PIN' in b and app.web.hdr == b'')
_, b = R('/login', {'pin': '4821'}, 1, '', HOME); check('login sets cookie', app.web.hdr.startswith(b'Set-Cookie: gas='))
TOK = app.web.token()
_, b = R('/', {}, 1, TOK, HOME); check('logged in: buttons, no PIN box', b'value=start' in b and b'name=pin' not in b and b'Log out' in b)
_, b = R('/', {}, 1, '', OWN); check('own wifi, default ap_pass: still locked', b'value=start' not in b)
R('/save', {'ap_pass': 'mysecret9'}, 1, TOK, HOME)
_, b = R('/', {}, 1, TOK, HOME); check('changing ap_pass logs phones out', b'value=start' not in b)
_, b = R('/', {}, 1, '', OWN); check('own wifi, own ap_pass: buttons, no login', b'value=start' in b and b'name=pin' not in b)
_, b = R('/settings', {}, 1, '', OWN); check('own wifi: settings without PIN box', b'name=pin' not in b)
R('/save', {'wifi_pass': '', 'name': 'Shed'}, 1, '', OWN); check('blank secret keeps value', app.cfg['ap_pass'] == 'mysecret9' and app.cfg['name'] == 'Shed')
R = lambda p, q, n: app.web.route(p, q, n, '', OWN)
_, b = R('/radio', {}, 1); check('radio page renders', b'Learn START' in b and b'not learned yet' in b)
# learn START twice and STOP twice, feeding the fob's pulses to capture()
for nm, bits in (('START', ID + '0001'), ('STOP', ID + '0010')):
    for k in range(2):
        _, b = R('/cmd', {'c': 'learn_' + nm.lower()}, 1)
        check('learn %s %d queued' % (nm, k + 1), app.pending == ('learn', nm) and b'Listening' in b)
        app.radio.capture = lambda ms=1500, max_edges=3000, feed=None, bits=bits: [(0, 12000)] + P.to_pulses(P.build_pulses(code(bits), 5))
        app.do_pending(1, None)
        check('learn %s %d result' % (nm, k + 1), ('once more' in app.learn_msg) if k == 0 else app.learn_msg.endswith('fixed'))
_, b = R('/radio', {}, 1); check('radio page shows fixed', b.count(b'fixed') >= 2)
_, b = R('/cmd', {'c': 'use_clone'}, 1); check('clone from web', b'cloned your remote' in b and app.radio.ready())
E_tx = []
_, b = R('/cmd', {'c': 'send_stop'}, 1); check('send STOP from web', b'Sent STOP' in b)
_, b = R('/cmd', {'c': 'pair'}, 1); check('pair from web', b'Sent START' in b)
_, b = R('/cmd', {'c': 'bogus'}, 1); check('unknown command refused', b'Unknown command' in b)
check('log records web learn', any('Web: learn START' in l for l in open('log.txt').read().splitlines()))
print('\nALL PASS' if ok else '\nFAILURES')
open('/tmp/web_radio.html', 'wb').write(R('/radio', {}, 1)[1])
