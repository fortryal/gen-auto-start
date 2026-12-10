"""Erase radio codes needs a dialled code; web profile Delete needs DELETE typed."""
import sys, os, json, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'firmware')); sys.path.insert(0, os.path.join(here, 'mock'))
from PIL import Image, ImageDraw
spec = importlib.util.spec_from_file_location('time', os.path.join(here, 'mock', 'time.py'))
T = importlib.util.module_from_spec(spec); sys.modules['time'] = T; spec.loader.exec_module(T)
d = '/tmp/gas_protect'; os.makedirs(d, exist_ok=True); os.chdir(d)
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
app.add_profile('WEN', 2)
u = app.ui
hasc = lambda: app.radio.db.get('active') is not None
app.select_profile(0); check('profile 1 has codes', hasc())
# Menu -> Radio / pairing -> Erase radio codes
u.level = 'home'; u.event('click', 0)
for _ in range(6): u.event('cw', 0)
u.event('click', 0); check('radio menu', u.level == 'radio')
for _ in range(8): u.event('cw', 0)
u.event('click', 0); check('erase asks for a code', u.level == 'code' and hasc())
real = u.code['code']
for _ in range(3): u.event('click', 0)
check('wrong code keeps codes, back in radio menu', (real == '000' or hasc()) and u.level == 'radio' and u.sel == 8)
u.event('click', 0); u.event('back', 0); check('BACK cancels', hasc() and u.level == 'radio')
app.ctl.state = G.RUNNING
u.event('click', 0)
for ch in u.code['code']:
    for _ in range(int(ch)): u.event('cw', 0)
    u.event('click', 0)
check('refused while running', hasc() and u.flash_msg == 'only when IDLE')
app.ctl.state = G.IDLE
u.event('click', 0)
for ch in u.code['code']:
    for _ in range(int(ch)): u.event('cw', 0)
    u.event('click', 0)
check('right code erases', not hasc() and u.flash_msg == 'Codes erased' and u.level == 'radio')
check('other profile untouched', len(app.prof.d['list']) == 2 and app.prof.d['list'][1]['name'] == 'WEN')
# web delete
app.cfg['ap_pass'] = 'secret12'
R = lambda q: app.web.route('/profile', q, 1, '', '192.168.4.2')[1]
_, b = app.web.route('/radio', {}, 1, '', '192.168.4.2'); check('delete box shown', b"placeholder='type DELETE'" in b)
b = R({'a': 'delete', 'n': '1'}); check('delete without word refused', b'Not deleted' in b and app.prof.count() == 2)
b = R({'a': 'delete', 'n': '1', 'confirm': 'delete'}); check('lowercase refused', app.prof.count() == 2)
b = R({'a': 'delete', 'n': '1', 'confirm': 'DELETE'}); check('DELETE deletes', b'Deleted' in b and app.prof.count() == 1)
# copy codes from another profile into the one in use
app.add_profile('Pred New', 1)
app.select_profile(0); app.radio.db.update(json.loads(json.dumps({'active': {'START': code(ID + '0001'), 'STOP': code(ID + '0010')}, 'mode': 'CLONE'})))
app.save_profiles(); app.select_profile(1)
check('new profile empty', not hasc())
_, b = app.web.route('/radio', {}, 1, '', '192.168.4.2'); check('copy row shown', b'Copy codes from' in b and b'type REPLACE' not in b)
app.ctl.state = G.RUNNING
b = R({'a': 'copy', 'src': '0'}); check('copy refused while running', not hasc())
app.ctl.state = G.IDLE
b = R({'a': 'copy', 'src': '0'}); check('copy works', b'Codes copied' in b and hasc() and app.radio.ready())
app.radio.db['active']['START']['bits'] = 'x'
check('independent copy', app.prof.d['list'][0]['rf']['active']['START']['bits'] != 'x')
_, b = app.web.route('/radio', {}, 1, '', '192.168.4.2'); check('REPLACE box when codes exist', b'type REPLACE' in b)
b = R({'a': 'copy', 'src': '0'}); check('overwrite needs REPLACE', b'Not copied' in b and app.radio.db['active']['START']['bits'] == 'x')
b = R({'a': 'copy', 'src': '0', 'confirm': 'REPLACE'}); check('REPLACE overwrites', app.radio.db['active']['START']['bits'].startswith(ID))
b = R({'a': 'copy', 'src': '1'}); check('copy from itself refused', b'pick another' in b or b'Not copied' in b)
app2 = M.App(); check('copy persisted', app2.prof.cur()['name'] == 'Pred New' and app2.radio.ready())
# codes without a fob
import rf_proto as P
app3 = M.App()
app3.add_profile('NoFob', 1)
check('nofob profile empty', not app3.radio.ready())
u3 = app3.ui; u3.level = 'radio'; u3.sel = M.U.RADIO_MENU.index('Codes, no fob'); u3.event('click', 0)
check('no codes: plain Yes/No', u3.level == 'confirm')
u3.event('cw', 0); u3.event('click', 0)
c = app3.radio.db['active']
check('codes made', app3.radio.ready() and app3.radio.db['mode'] == 'NEWID' and c['START']['bits'][20:] == '0100' and c['STOP']['bits'][20:] == '1000'
      and c['START']['bits'][:20] == c['STOP']['bits'][:20] and c['START']['bits'][:20] != ID and c['START']['short'] == 343)
check('made codes transmit', app3.radio.code('START') is not None and len(P.build_pulses(c['START'], 3)) > 40)
check('new ID works from made codes', app3.radio.use_new_id() == 'new remote ID made - pair it')
u3.level = 'radio'; u3.sel = M.U.RADIO_MENU.index('Codes, no fob'); u3.event('click', 0)
check('existing codes: needs dialled code', u3.level == 'code')
u3.event('back', 0)
app3.cfg['ap_pass'] = 'secret12'
RW = lambda q: app3.web.route('/cmd', q, 1, '', '192.168.4.2')[1]
before = dict(app3.radio.db['active']['START'])
b = RW({'c': 'make'}); check('web make refused without REPLACE', b'Not changed' in b and app3.radio.db['active']['START'] == before)
b = RW({'c': 'make', 'confirm': 'REPLACE'}); check('web make with REPLACE', b'codes made' in b and app3.radio.db['active']['START']['bits'] != before['bits'])
_, b = app3.web.route('/radio', {}, 1, '', '192.168.4.2'); check('radio page has no-fob section', b'Make codes without a fob' in b)
print('ALL PASS' if ok else 'FAILURES')
