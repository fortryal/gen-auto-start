"""1.1.0 web API on the desktop bench (replaces the 1.0.0 tests test_webradio, test_protect, test_backup,
test_profiles and test_factory). Runs the real firmware with the simulated Predator, fob and inverter from
devserver.py, calls the API the way the page does, and moves the clock forward by itself (no browser, no waiting).

  python3 test_api.py
"""
import os, sys, json
os.environ['GAS_DIR'] = '/tmp/gas_api'
os.environ['GAS_FRESH'] = '1'
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import devserver as D

E, G, M = D.E, D.G, D.M
ok = True
HOME, OWN = '192.168.1.50', '192.168.4.2'        # a phone on the home Wi-Fi / on the box's own Wi-Fi
COOKIE = ['']


def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name)
    ok &= bool(cond)


def call(path, body=None, client=HOME, cookie=None, q=None):
    """One API call as the page makes it. Keeps the login cookie the box hands out."""
    a = D.app
    a.web.body = json.dumps(body).encode() if isinstance(body, (dict, list)) else (body or b'')
    ctype, out = a.web.route(path, q or {}, a.clock.now(), COOKIE[0] if cookie is None else cookie, client)
    h = a.web.hdr.decode()
    if 'Set-Cookie: gas=' in h:
        COOKIE[0] = h.split('Set-Cookie: gas=')[1].split(';')[0]
    if a.pending:
        a.do_pending(a.clock.now(), None)
    try:
        return json.loads(out)
    except ValueError:
        return out


def run(secs, step=0.1):
    """Move the bench clock forward, running the firmware loop and the simulated generator."""
    for _ in range(int(secs / step)):
        E.t_ms[0] += int(step * 1000)
        D.GEN.tick(D.app.clock.now())
        D.app.step(None)


def reboot():
    """What the box does after a restore or reset: start again from what is saved in flash."""
    a = M.App()
    a.radio.capture = D.fob_capture
    a.inp.poll_ac = lambda: a.inp.ac_hz
    inner = a.do_pending

    def dp(now, feed):
        if a.pending:
            D.FOB['btn'] = a.pending[1]
        inner(now, feed)
    a.do_pending = dp
    D.app = a
    run(1)
    return a


def st():
    return call('/api/status')


def add_predator(name='Predator 5000', fob='B49B3'):
    """The guided setup's clone path, as the page runs it."""
    D.FOB.update(id=fob, make='pred')
    r = [call('/api/setup', {'a': 'begin', 'make': 'pred'})]
    for b in ('START', 'START', 'STOP', 'STOP'):
        r.append(call('/api/setup', {'a': 'learn', 'b': b}))
    r.append(call('/api/setup', {'a': 'clone'}))
    r.append(call('/api/setup', {'a': 'finish', 'name': name, 'use': True}))
    return r


# ------------------------------------------------------------------ 1. who may use the page
print('-- login and passwords')
run(2)
s = call('/api/status', cookie='')
check('status answers without a login', s['v'] == G.VERSION and s['auth'] is False)
check('defaults flagged for the Home warning', s['pin_default'] and s['ap_default'])
check('secrets never sent', not any(k in s['cfg'] for k in ('web_pin', 'ap_pass', 'wifi_pass')))
check('commands locked without a login', call('/api/cmd', {'c': 'start'}, cookie='')['msg'] == 'locked')
check('own Wi-Fi still needs the PIN while its password is the default', call('/api/cmd', {'c': 'ack'}, client=OWN, cookie='')['msg'] == 'locked')
check('wrong PIN refused', call('/api/login', {'pin': '9999'})['ok'] is False and COOKIE[0] == '')
check('default PIN logs in', call('/api/login', {'pin': '1234'})['ok'] and len(COOKIE[0]) == 24)
check('cookie opens the API', call('/api/cmd', {'c': 'ack'})['ok'])
check('PIN must be 4-8 digits', call('/api/set', {'web_pin': '12a4'})['ok'] is False and D.app.cfg['web_pin'] == '1234')
check('box Wi-Fi password: 8+ characters', call('/api/set', {'ap_pass': 'short'})['ok'] is False)
check('box Wi-Fi password: not the default', call('/api/set', {'ap_pass': G.DEFAULT_AP_PASS})['ok'] is False)
check('home Wi-Fi password: 8+ characters', call('/api/set', {'wifi_pass': 'abc'})['ok'] is False)
old = COOKIE[0]
r = call('/api/set', {'web_pin': '4821'})
check('new PIN saved, this browser gets a new cookie', r['ok'] and D.app.cfg['web_pin'] == '4821' and COOKIE[0] != old)
check('old cookie no longer works', call('/api/cmd', {'c': 'ack'}, cookie=old)['msg'] == 'locked')
r = call('/api/set', {'ap_pass': 'barn-gen-42'})
check('box Wi-Fi password changed (box restarts)', r['ok'] and 'Restarting' in r['msg'] and D.app.reboot_at)
D.app.reboot_at = 0
check('own Wi-Fi needs no PIN once its password is changed', call('/api/cmd', {'c': 'ack'}, client=OWN, cookie='')['ok'])
check('home Wi-Fi still needs it', call('/api/cmd', {'c': 'ack'}, cookie='')['msg'] == 'locked')
s = st()
check('warning gone after both changed', not s['pin_default'] and not s['ap_default'])
call('/api/logout')
check('logout clears the cookie', COOKIE[0] == '')
call('/api/login', {'pin': '4821'})

# ------------------------------------------------------------------ 2. adding generators
print('-- generators')
s = st()
check('starts blank: no generators', s['gens'] == [] and s['active'] == -1)
check('Start refused with no generator', (call('/api/cmd', {'c': 'start'}), run(1), D.app.ctl.state == G.IDLE)[2])
r = add_predator()
check('Predator taught by fob and cloned', all(x['ok'] for x in r) and 'cloned' in r[-2]['msg'])
s = st()
g = s['gens'][0] if s['gens'] else {}
check('generator listed, ready, in use', g.get('name') == 'Predator 5000' and g.get('ready') and s['active'] == 0)
check('it carries the fob ID', g.get('hex') == 'B49B3' and g.get('src') == 'clone')
check('Predator defaults: Start pressed twice, 0.5 s each', g['cfg']['start_press'] == 2 and g['cfg']['start_ms'] == 500)
call('/api/cmd', {'c': 'start'})
run(25)
check('Start runs it', D.GEN.on and D.app.ctl.state == G.RUNNING)
check('setup refused while running', call('/api/setup', {'a': 'begin', 'make': 'wen'})['ok'] is False)
check('timing locked while running', call('/api/gen', {'a': 'timing', 'i': 0, 'cfg': {'start_wait_s': 30}})['ok'] is False)
call('/api/cmd', {'c': 'stop'})
run(25)
check('Stop stops it', not D.GEN.on and D.app.ctl.state == G.IDLE)

# a WEN with the box's own remote ID (no fob): new ID, then pairing
r = call('/api/setup', {'a': 'begin', 'make': 'wen'})
r2 = call('/api/setup', {'a': 'newid'})
n = len(E.rf_frames)
r3 = call('/api/setup', {'a': 'pair'})
run(2)
check('WEN: new remote ID made', r['ok'] and r2['ok'])
check('WEN: pairing sends ON+OFF', r3['ok'] and r3['msg'] == 'Sent ON+OFF' and len(E.rf_frames) > n)
check('setup leaves the generator in use alone', D.app.prof.index() == 0 and st()['setup']['make'] == 'wen')
r = call('/api/setup', {'a': 'finish', 'name': 'WEN DF452iX', 'use': False})
s = st()
check('WEN added, Predator still in use', r['ok'] and [x['name'] for x in s['gens']] == ['Predator 5000', 'WEN DF452iX'] and s['active'] == 0)
check('WEN marked as its own ID', s['gens'][1]['src'] == 'own' and s['gens'][1]['ready'])
check('Send needs the generator in use', call('/api/gen', {'a': 'send', 'i': 1, 'b': 'START'})['ok'] is False)
check('switch to the WEN', call('/api/gen', {'a': 'use', 'i': 1})['ok'] and st()['active'] == 1)
check('rename', call('/api/gen', {'a': 'rename', 'i': 1, 'name': 'Barn WEN'})['ok'] and st()['gens'][1]['name'] == 'Barn WEN')
r = call('/api/gen', {'a': 'timing', 'i': 1, 'cfg': {'stop_wait_s': 40, 'start_press': 2}})
g = st()['gens'][1]
check('timing saved for that generator only', r['ok'] and g['cfg']['stop_wait_s'] == 40 and g['cfg']['start_press'] == 2
      and st()['gens'][0]['cfg']['stop_wait_s'] != 40)
check('in-use timing applied to the controller', D.app.cfg['stop_wait_s'] == 40)

# cancel changes nothing
call('/api/setup', {'a': 'begin', 'gi': 0})
call('/api/setup', {'a': 'cancel'})
s = st()
check('cancel: nothing changed', s['setup'] is None and len(s['gens']) == 2 and s['gens'][0]['hex'] == 'B49B3')
check('setup gone after cancel', call('/api/setup', {'a': 'clone'})['ok'] is False)

# ------------------------------------------------------------------ 3. backup and restore
print('-- backup and restore')
call('/api/gen', {'a': 'use', 'i': 0})
call('/api/set', {'mode': 'MANUAL', 'tries': 4})
bk = call('/api/backup')
check('backup holds settings, PIN and both generators', bk.get('type') == 'GenAutoStart backup' and bk['config']['web_pin'] == '4821'
      and len(bk['profiles']['list']) == 2 and bk['config']['mode'] == 'MANUAL')
call('/api/set', {'mode': 'AUTO', 'tries': 2})
call('/api/gen', {'a': 'delete', 'i': 1})
check('changed after the backup', len(st()['gens']) == 1 and D.app.cfg['tries'] == 2)
check('not a backup: refused', call('/api/restore', b'{"hello": 1}')['ok'] is False)
check('broken file: refused', call('/api/restore', b'not json')['ok'] is False)
r = call('/api/restore', json.dumps(bk).encode())
check('restore accepted, box restarts', r['ok'] and D.app.reboot_at)
reboot()
call('/api/login', {'pin': '4821'})
s = st()
check('after restart: both generators back', [x['name'] for x in s['gens']] == ['Predator 5000', 'Barn WEN'] and s['active'] == 0)
check('after restart: settings back', D.app.cfg['mode'] == 'MANUAL' and D.app.cfg['tries'] == 4)
check('after restart: Barn WEN timing back', s['gens'][1]['cfg']['stop_wait_s'] == 40)
call('/api/cmd', {'c': 'start'})
run(25)
check('restored Predator still starts', D.GEN.on)
call('/api/cmd', {'c': 'stop'})
run(25)

# a backup from 1.0.0
old = {'type': 'GenAutoStart backup', 'version': '1.0.0',
       'config': {'mode': 'OFF', 'buzzer': 0, 'start_tries': 5, 'web_pin': '4821', 'ap_pass': 'barn-gen-42', 'oled': 'SSD1306'},
       'profiles': bk['profiles'], 'stats': {}}
check('1.0.0 backup accepted', call('/api/restore', json.dumps(old).encode())['ok'])
reboot()
c = D.app.cfg
check('1.0.0 backup converted: OFF -> MANUAL', c['mode'] == 'MANUAL')
check('1.0.0 backup converted: buzzer off -> both beeps off, tries kept', not c['beep_start'] and not c['beep_alarm'] and c['tries'] == 5)
check('1.0.0 backup converted: screen option dropped', 'oled' not in c)
call('/api/login', {'pin': '4821'})

# ------------------------------------------------------------------ 4. delete and resets
print('-- delete and resets')
call('/api/cmd', {'c': 'start'})
run(25)
check('switching refused while running', call('/api/gen', {'a': 'use', 'i': 1})['ok'] is False and st()['active'] == 0)
check('the generator in use can not be deleted', call('/api/gen', {'a': 'delete', 'i': 0})['ok'] is False and len(st()['gens']) == 2)
check('reset refused while running', call('/api/reset', {'what': 'all'})['ok'] is False)
call('/api/cmd', {'c': 'stop'})
run(25)
r = call('/api/reset', {'what': 'hist'})
s = st()
check('clear history: counts and list emptied, generators kept', r['ok'] and s['stats'].get('starts', 0) == 0 and len(s['gens']) == 2)
r = call('/api/reset', {'what': 'set'})
check('reset settings accepted, box restarts', r['ok'] and D.app.reboot_at)
reboot()
c = D.app.cfg
check('settings back to factory (PIN 1234, AUTO, 3 tries)', c['web_pin'] == G.DEFAULT_PIN and c['mode'] == 'AUTO' and c['tries'] == 3
      and c['ap_pass'] == G.DEFAULT_AP_PASS)
check('generators kept by reset settings', D.app.prof.names() == ['Predator 5000', 'Barn WEN'])
call('/api/login', {'pin': '1234'})
check('generator timing kept by reset settings', st()['gens'][1]['cfg']['stop_wait_s'] == 40)
r = call('/api/reset', {'what': 'all'})
check('factory default accepted', r['ok'])
reboot()
call('/api/login', {'pin': '1234'})
s = st()
check('factory default: no generators, blank', s['gens'] == [] and s['active'] == -1 and not os.path.exists('history.json'))
check('factory default: defaults back', D.app.cfg['mode'] == 'AUTO' and s['pin_default'] and s['ap_default'])

print('ALL PASS' if ok else 'SOME FAILED')
sys.exit(0 if ok else 1)
