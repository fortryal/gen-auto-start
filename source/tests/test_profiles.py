"""Generator profiles: first boot, isolation, switching, limits, web and panel."""
import sys, os, json, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
from PIL import Image, ImageDraw
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
mt = importlib.util.module_from_spec(spec); spec.loader.exec_module(mt); sys.modules['time'] = mt
d = '/tmp/gas_profiles'; os.makedirs(d, exist_ok=True); os.chdir(d)
for f in os.listdir('.'): os.remove(f)
import sim_env as E
import gas_core as G
ok = True
def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name); ok &= bool(cond)
code = lambda b: dict(bits=b, nbits=24, repeats=5, short=330, long=990, trailer=330, gap=10230, variants=1)
A_ID = '10110010011101001101'; B_ID = '01001101100010110010'
# a controller with one profile holding codes, settings in config.json (start delay changed, Predator presses)
json.dump({'active': 0, 'list': [{'name': 'Generator 1', 'rf': {'active': {'START': code(A_ID + '0001'), 'STOP': code(A_ID + '0010')}, 'mode': 'CLONE'}, 'cfg': {}}]}, open('profiles.json', 'w'))
json.dump({'req_on_s': 45, 'start_press': 2, 'web_pin': '4821', 'ap_pass': 'secret12'}, open('config.json', 'w'))
import main as M
app = M.App()
check('first profile: one profile named Generator 1', app.prof.names() == ['Generator 1'])
check('first profile: codes kept', app.radio.ready() and app.radio.code('START')['bits'].startswith(A_ID))
check('first profile: settings kept', app.cfg['req_on_s'] == 45 and app.cfg['start_press'] == 2)
check('profiles.json written', os.path.exists('profiles.json'))
# add a WEN profile from the template
err = app.add_profile('WEN DF452iX', 2)
check('add ok and switched', err is None and app.prof.index() == 1 and app.prof.cur()['name'] == 'WEN DF452iX')
check('WEN template: 1 press each, 120 s start timeout', app.cfg['start_press'] == 1 and app.cfg['stop_press'] == 1 and app.cfg['start_wait_s'] == 120)
check('shared setting unchanged', app.cfg['req_on_s'] == 45)
check('new profile has no codes', not app.radio.ready())
# learn codes into the WEN profile (simulate)
app.radio.db['learned'] = {'START': [code(B_ID + '0001')] * 2, 'STOP': [code(B_ID + '0010')] * 2}
app.radio.use_clone()
check('WEN codes active', app.radio.code('START')['bits'].startswith(B_ID))
# change a profile setting and a shared one while on WEN
app.cfg['ex_int_m'] = 120; app.cfg['req_off_s'] = 90; app.save_config()
# switch back
check('switch to Predator', app.select_profile(0) is None and app.prof.index() == 0)
check('Predator codes back', app.radio.code('START')['bits'].startswith(A_ID))
check('Predator presses back', app.cfg['start_press'] == 2 and app.cfg['start_wait_s'] == 45)
check('Predator exercise interval unchanged', app.cfg['ex_int_m'] == 600)
check('shared change carried over', app.cfg['req_off_s'] == 90)
check('switch to WEN keeps its settings', app.select_profile(1) is None and app.cfg['ex_int_m'] == 120 and app.cfg['start_press'] == 1)
# persistence across a restart
cfg_saved = json.load(open('config.json'))
app2 = M.App()
check('after restart: WEN active, its codes and presses', app2.prof.index() == 1 and app2.radio.code('START')['bits'].startswith(B_ID) and app2.cfg['start_press'] == 1)
check('after restart: Predator still has its codes', app2.prof.d['list'][0]['rf']['active']['START']['bits'].startswith(A_ID))
# erase only clears the active profile
app2.radio.erase()
check('erase clears active only', not app2.radio.ready() and app2.prof.d['list'][0]['rf'].get('active'))
app2.select_profile(0)
# limit of 4
app2.add_profile('P3'); app2.add_profile('P4')
check('four profiles', app2.prof.count() == 4)
check('fifth refused', app2.add_profile('P5') is not None and app2.prof.count() == 4)
# delete rules
check("can't delete the profile in use", app2.delete_profile(app2.prof.index()) is not None)
check('delete another', app2.delete_profile(2) is None and app2.prof.count() == 3 and app2.prof.index() == 2)
check('rename', app2.rename_profile(0, 'Predator 5000') is None and app2.prof.names()[0] == 'Predator 5000')
# no switching while the generator is being controlled
app2.select_profile(0)
app2.ctl.state = G.RUNNING
check('switch refused while running', app2.select_profile(1) == 'only when IDLE' and app2.prof.index() == 0)
check('add refused while running', app2.add_profile('X') == 'only when IDLE')
app2.ctl.state = G.IDLE
# web
R = app2.web.route
_, b = R('/radio', {}, 1, '', '192.168.4.2')
check('web radio page lists profiles', b'Generator profile (3 of 4)' in b and b'Predator 5000' in b and b'value=use' in b)
_, b = R('/profile', {'a': 'use', 'n': '1'}, 1, '', '192.168.4.2')
check('web switch', b'Now using WEN DF452iX' in b and app2.prof.index() == 1)
_, b = R('/profile', {'a': 'use', 'n': '0'}, 1, '', '192.168.1.9')
check('web switch needs login', b'Not logged in' in b and app2.prof.index() == 1)
_, b = R('/', {}, 1, '', '192.168.4.2'); check('status shows profile', b'Generator profile' in b and b'WEN DF452iX' in b)
_, b = R('/settings', {}, 1, '', '192.168.4.2'); check('settings marks profile keys', b'Start presses *' in b)
# panel: Menu -> Generator profile -> pick Predator -> No, then Yes
u = app2.ui; u.level = 'home'
u.event('click', 0)
for _ in range(5): u.event('cw', 0)
u.event('click', 0); check('panel: profile list opens on the active one', u.level == 'profiles' and u.sel == 1)
u.event('ccw', 0); u.event('click', 0); check('panel: confirm screen', u.level == 'confirm')
u.event('click', 0); check('panel: No keeps WEN', app2.prof.index() == 1 and u.level == 'profiles')
u.event('ccw', 0); u.event('click', 0); u.event('cw', 0); u.event('click', 0)
check('panel: Yes switches to Predator', app2.prof.index() == 0 and app2.cfg['start_press'] == 2)
# pairing signal per profile
import rf_proto as P
check('Predator profile pairs with START', app2.cfg['pair_sig'] == 'START' and app2.pair_send() in ('Sent START', 'No radio code'))
app2.select_profile(1)
check('WEN profile pairs with ON+OFF', app2.cfg['pair_sig'] == 'ON+OFF')
app2.radio.db['learned'] = {'START': [code(B_ID + '0001')] * 2, 'STOP': [code(B_ID + '0010')] * 2}
app2.radio.use_clone()
both = app2.radio.code('BOTH')
check('ON+OFF code = same ID, button bits OR-ed', both and both['bits'] == B_ID + '0011')
sent = []
orig = app2.radio.press
app2.radio.press = lambda nm, ms: sent.append((nm, ms)) or True
check('WEN Pair sends BOTH ~1 s', app2.pair_send() == 'Sent ON+OFF' and sent[-1] == ('BOTH', 1000))
app2.select_profile(0)
check('Predator Pair sends START 2.5 s', app2.pair_send() == 'Sent START' and sent[-1] == ('START', 2500))
app2.radio.press = orig
app2.select_profile(1)
app2.radio.use_new_id()
nb = app2.radio.code('BOTH'); ns = app2.radio.code('START'); nt = app2.radio.code('STOP')
check('new ID: ON+OFF uses the new ID', nb['bits'][:20] == ns['bits'][:20] != B_ID and nb['bits'][20:] == '0011')
u.level = 'pair'; img = None
_, b = R('/radio', {}, 1, '', '192.168.4.2'); check('web pair steps follow profile (WEN)', b'pairs the WEN way' in b)
print('ALL PASS' if ok else 'SOME FAILED'); sys.exit(0 if ok else 1)
