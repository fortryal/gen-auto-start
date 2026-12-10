"""Factory reset: needs a dialled code (panel) or a typed word (web); settings-only keeps profiles."""
import sys, os, json, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
from PIL import Image, ImageDraw
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
T = importlib.util.module_from_spec(spec); sys.modules['time'] = T; spec.loader.exec_module(T)
d = '/tmp/gas_factory'; os.makedirs(d, exist_ok=True); os.chdir(d)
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
app = M.App()
app.add_profile('WEN DF452iX', 2)          # WEN in use: 1 press, ON+OFF
u = app.ui
# panel: Menu -> Reset... -> Reset settings -> code screen
u.level = 'home'; u.event('click', 0)
for _ in range(7): u.event('cw', 0)
u.event('click', 0); check('Reset... submenu', u.level == 'reset')
u.event('cw', 0); u.event('click', 0); check('code screen', u.level == 'code' and len(u.code['code']) == 3)
real = u.code['code']
# a careless 3 presses -> wrong code, nothing reset
for _ in range(3): u.event('click', 0)
check('wrong code refused', u.level == 'reset' and app.reboot_at == 0 and (real == '000' or u.flash_msg == 'Wrong code'))
# BACK cancels
u.event('click', 0); u.event('back', 0); check('BACK cancels', u.level == 'reset' and app.reboot_at == 0)
# right code
u.event('click', 0); real = u.code['code']
for ch in real:
    for _ in range(int(ch)): u.event('cw', 0)
    u.event('click', 0)
check('right code resets and schedules restart', app.reboot_at > 0)
cfg = json.load(open('config.json'))
check('shared settings back to factory', cfg['req_on_s'] == 30 and cfg['web_pin'] == '1234' and cfg['ap_pass'] == 'generator' and cfg['wifi_ssid'] == '')
check('active profile settings kept', cfg['start_press'] == 1 and cfg['pair_sig'] == 'ON+OFF')
check('profiles and codes kept', os.path.exists('profiles.json') and len(json.load(open('profiles.json'))['list']) == 2)
# restart and check
app2 = M.App()
check('after restart: Predator codes still there', app2.prof.d['list'][0]['rf']['active']['START']['bits'].startswith(ID))
# web: needs login and the typed word
app2.cfg['ap_pass'] = 'secret12'
R = app2.web.route
_, b = R('/settings', {}, 1, '', '192.168.4.2'); check('settings page has reset section', b'Type ERASE' in b and b'Type RESET' in b)
_, b = R('/factory', {'what': 'all', 'confirm': 'erase'}, 1, '', '192.168.4.2'); check('web: wrong word refused', b'Nothing was reset' in b and os.path.exists('profiles.json'))
_, b = R('/factory', {'what': 'all', 'confirm': 'ERASE'}, 1, '', '192.168.1.9'); check('web: not logged in refused', b'Not logged in' in b and os.path.exists('profiles.json'))
app2.ctl.state = G.RUNNING
_, b = R('/factory', {'what': 'all', 'confirm': 'ERASE'}, 1, '', '192.168.4.2'); check('web: refused while running', b'only when IDLE' in b and os.path.exists('profiles.json'))
app2.ctl.state = G.IDLE
_, b = R('/factory', {'what': 'all', 'confirm': 'ERASE'}, 1, '', '192.168.4.2')
check('web: ERASE erases everything', b'Everything erased' in b and not any(os.path.exists(f) for f in ('profiles.json', 'config.json', 'stats.json')))
app3 = M.App()
check('after erase: one empty profile, factory settings', app3.prof.count() == 1 and not app3.radio.ready() and app3.cfg['web_pin'] == '1234' and app3.cfg['start_press'] == 2)
print('ALL PASS' if ok else 'SOME FAILED'); sys.exit(0 if ok else 1)
