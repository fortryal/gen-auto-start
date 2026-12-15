"""The front panel (gas_ui) on the test bench: knob and BACK events in, screen text out. Also saves pictures of the
screens to /tmp/panel_*.png."""
import os, sys
os.environ['GAS_DIR'] = '/tmp/gas_panel'
here = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(here, 'devserver.py')).read().split("if __name__ == '__main__':")[0])

ok = True


def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name); ok &= bool(cond)


def run(sec):
    for _ in range(int(sec * 10)):
        E.t_ms[0] += 100
        GEN.tick(app.clock.now())
        app.step(None)


def ev(*names):
    for n in names:
        app.ui.event(n, app.clock.now())
        if app.pending:
            app.do_pending(app.clock.now(), None)
        run(0.2)


def screen(name=None):
    app.ui.draw(app.disp, app.clock.now())
    txt = '\n'.join(o[1] for o in getattr(app.disp, 'ops', []) if o[0] == 'text')
    if name:
        app.disp.render().save('/tmp/panel_%s.png' % name)
    return txt


def pick(label):
    """Turn to the menu line that starts with label and press."""
    for _ in range(12):
        t = app.ui.top()
        if t['k'] == 'list':
            it = app.ui.items(t, app.clock.now())
            if it[t['sel']][0].strip(' *').startswith(label):
                return ev('click')
        if t['k'] == 'wiz':
            opts = app.ui.wz_def()[2]
            if opts and opts[t['sel']][0].startswith(label):
                return ev('click')
        if t['k'] == 'ask':
            t['sel'] = 1 if label == 'Yes' else 0
            return ev('click')
        ev('cw')
    raise AssertionError('no line ' + label)


run(1)
s = screen('blank')
check('blank box: STATUS page, no generator', 'STATUS' in s and 'Add one in Menu' in s)
ev('click'); s = screen('menu_blank')
check('menu has no Start without a generator', 'Start generator' not in s and 'Generators' in s)

# add a Predator by teaching its fob, from the knob
pick('Generators'); pick('+ Add generator'); s = screen('add_make')
check('add: which make?', 'Which make?' in s)
pick('Predator'); s = screen('teach')
check('teach screen', 'Hold remote near' in s and 'Listen Start' in s)
for _ in range(4):
    pick('Listen')
s = screen('teach_done')
check('both buttons heard twice', 'Start: ok' in s and 'Stop:  ok' in s)
pick('Next'); s = screen('test')
check('test step', 'Start it now' in s)
pick('Start'); run(9); s = screen('didstart')
check('generator started from the test', GEN.on and 'Did it start?' in s)
pick('Yes'); run(4); s = screen('done')
check('done: add Predator 1?', 'Predator 1' in s and 'Use it now?' in s and not GEN.on)
pick('Yes'); run(0.5)
check('generator added and in use', app.prof.names() == ['Predator 1'] and app.prof.index() == 0 and app.radio.ready())

# start and stop from the menu
app.ui.home(); run(0.3)
ev('click'); pick('Start generator'); ev('click')
check('confirm starts on No: a second press starts nothing', app.ctl.state == G.IDLE and app.ui.top()['id'] == 'menu')
app.ui.home(); run(0.3)
ev('click'); pick('Start generator'); pick('Yes'); run(18); s = screen('running')
check('running from the panel', G.STATE_NAMES[app.ctl.state] == 'RUNNING' and 'Run ' in s)
ev('click'); pick('Stop generator'); pick('Yes'); run(20)
check('stopped from the panel', app.ctl.state == G.IDLE and not GEN.on)

# a setting: Start delay 10 -> 20 (two clicks of 5 s)
app.ui.home(); ev('click'); pick('Settings'); pick('Running auto'); pick('Start delay'); s = screen('edit')
check('edit screen', 'START DELAY' in s and 'Turn, then press' in s)
ev('cw', 'cw', 'click')
check('start delay saved as 20 s', app.cfg['req_on_s'] == 20)
ev('back')
pick('This box'); s = screen('thisbox')
check('This box group lists the inverter signal and AC leads', 'Inverter' in s and 'AC leads' in s)
app.ui.home()

# mode
ev('click'); pick('Mode'); pick('Manual'); run(0.3)
check('mode set to Manual', app.cfg['mode'] == 'MANUAL')
app.ui.home(); s = screen('status_manual')
check('status shows MAN', 'MAN' in s and 'Manual mode' in s)

# timing for the generator
ev('click'); pick('Generators'); pick('Predator 1'); s = screen('gen')
check('generator menu', 'Send Start' in s and 'Teach remote' in s and 'New remote ID' in s)
pick('Timing'); s = screen('timing')
check('timing list', 'Start press' in s and 'Start wait' in s)
app.ui.home()

# reset with a wrong code does nothing
ev('click'); pick('Reset'); pick('Factory reset'); s = screen('code')
check('dial code screen', 'Dial code' in s)
ev('click', 'click', 'click')
check('wrong code refused', app.prof.count() == 1 and app.reboot_at == 0)

# alarm silenced with BACK on the status page
app.cfg['mode'] = 'AUTO'; GEN.fail = True
app.ui.home(); app.ctl.cmd('start'); run(150)
check('three failed starts -> alarm', app.ctl.state == G.FAULT and app.ctl.alarm)
s = screen('alarm')
check('status says why', "Didn't start" in s)
ev('back')
check('BACK silences the alarm', not app.ctl.alarm)
ev('click'); s = screen('menu_fault')
check('menu offers Clear alarm', 'Clear alarm' in s)
pick('Clear alarm'); run(1)
check('cleared', app.ctl.state == G.IDLE)

# history and about pages
app.ui.home(); ev('cw'); s = screen('history')
check('history page', 'HISTORY' in s and 'Starts 1' in s)
ev('cw'); s = screen('about')
check('about page', 'Firmware ' + G.VERSION in s and 'Board Rev A' in s)
ev('cw'); s = screen()
check('turning wraps back to Status', 'STATUS' in s)
print('\nALL PASS' if ok else '\nSOME FAILED')
