"""Backup download, log download and restore."""
import sys, os, json, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
from PIL import Image, ImageDraw
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
T = importlib.util.module_from_spec(spec); sys.modules['time'] = T; spec.loader.exec_module(T)
d = '/tmp/gas_backup'; os.makedirs(d, exist_ok=True); os.chdir(d)
for f in os.listdir('.'): os.remove(f)
import sim_env as E
import gas_core as G
ok = True
def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name); ok &= bool(cond)
code = lambda b: dict(bits=b, nbits=24, repeats=5, short=330, long=990, trailer=330, gap=10230, variants=1)
ID = '10110010011101001101'
json.dump({'active': 0, 'list': [{'name': 'Generator 1', 'rf': {'active': {'START': code(ID + '0001'), 'STOP': code(ID + '0010')}, 'mode': 'CLONE'}, 'cfg': {}}]}, open('profiles.json', 'w'))
json.dump({'req_on_s': 45, 'web_pin': '4821', 'ap_pass': 'secret12', 'wifi_ssid': 'Home'}, open('config.json', 'w'))
import main as M
import main as M
app = M.App()
app.prof.rename(0, 'Pred 5000 CR'); app.add_profile('WEN', 2)
app.cfg.update(ap_pass='secret12', web_pin='4821', wifi_ssid='Home', wifi_pass='hpass99', req_on_s=45); app.save_config()
app.stats['starts_ok'] = 7; app.save_stats()
app.log('hello log')
W = app.web
OWN = '192.168.4.2'
R = lambda p, q=None: W.route(p, q or {}, 5, '', OWN)
ct, b = W.route('/backup', {}, 5, '', '192.168.1.9'); check('backup needs login', b'Not logged in' in b)
ct, b = R('/backup'); bk = json.loads(b)
check('backup is a download', 'attachment' in ct and 'GenAutoStart_backup.json' in ct)
check('backup has everything', bk['type'] == 'GenAutoStart backup' and bk['config']['wifi_pass'] == 'hpass99' and len(bk['profiles']['list']) == 2
      and bk['profiles']['list'][0]['rf']['active']['START']['bits'].startswith(ID) and bk['stats']['starts_ok'] == 7)
ct, b = R('/logfile'); check('log download', 'attachment' in ct and b'hello log' in b)
_, b = R('/settings'); check('settings page has backup section', b'Download backup' in b and b'type RESTORE' in b)
# wreck things, then restore
app.select_profile(0); app.radio.erase(); app.cfg['req_on_s'] = 99; app.save_config(); app.stats['starts_ok'] = 0
W.body = json.dumps(bk).encode()
_, b = R('/restore', {'confirm': 'restore'}); check('restore needs RESTORE', b'Not restored' in b and app.reboot_at == 0)
W.body = b'garbage'
_, b = R('/restore', {'confirm': 'RESTORE'}); check('garbage refused', b'not readable' in b)
W.body = b'{"a": 1}'
_, b = R('/restore', {'confirm': 'RESTORE'}); check('wrong json refused', b'not a GenAutoStart' in b)
app.ctl.state = G.RUNNING; W.body = json.dumps(bk).encode()
_, b = R('/restore', {'confirm': 'RESTORE'}); check('refused while running', b'only when IDLE' in b)
app.ctl.state = G.IDLE
_, b = R('/restore', {'confirm': 'RESTORE'}); check('restore ok', b'Restored' in b and app.reboot_at > 0)
a2 = M.App()
check('after restart: codes back', a2.prof.d['list'][0]['rf']['active']['START']['bits'].startswith(ID) and a2.prof.count() == 2)
check('after restart: settings and stats back', a2.cfg['req_on_s'] == 45 and a2.cfg['wifi_pass'] == 'hpass99' and a2.stats['starts_ok'] == 7)
check('active profile restored', a2.prof.cur()['name'] == bk['profiles']['list'][bk['profiles']['active']]['name'])
print('ALL PASS' if ok else 'FAILURES')
