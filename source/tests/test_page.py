"""The real web page against the real firmware on the test bench (devserver.py), in a headless browser.
Needs: pip install playwright && playwright install chromium."""
import os, sys, json, subprocess, time, urllib.request, asyncio
from playwright.async_api import async_playwright

here = os.path.dirname(os.path.abspath(__file__))
PORT = 8811
B = 'http://localhost:%d' % PORT
env = dict(os.environ, GAS_PORT=str(PORT), GAS_DIR='/tmp/gas_page', GAS_FRESH='1', GAS_SPEED='1')
srv = subprocess.Popen([sys.executable, os.path.join(here, 'devserver.py')], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
for _ in range(50):
    try:
        urllib.request.urlopen(B + '/dev/state'); break
    except Exception:
        time.sleep(0.2)
dev = lambda p: json.loads(urllib.request.urlopen(B + '/dev/' + p).read())
ok = True


def check(name, cond):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name); ok &= bool(cond)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 420, 'height': 1000})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        V = lambda: pg.inner_text('#view')

        async def pin(code='1234'):
            if await pg.locator('#dIn').count():
                await pg.fill('#dIn', code); await pg.click('#dOk'); await pg.wait_for_timeout(600)

        await pg.goto(B + '/'); await pg.wait_for_timeout(1500)
        t = await V()
        check('blank box: no generator yet', 'No generator yet' in t and 'Add a generator' in t)
        check('default PIN and Wi-Fi password warnings', 'PIN is still 1234' in t and 'default password' in t)

        # add a Predator by teaching its fob
        await pg.click('[data-a=addhome]'); await pin(); await pg.wait_for_timeout(300)
        await pg.click('[data-a=wmake][data-v=pred]'); await pg.wait_for_timeout(800)
        check('teach step', 'Teach me your remote' in await V())
        for k in range(4):
            await pg.click('[data-a=wlisten]'); await pg.wait_for_timeout(2600)
        t = await V()
        check('both buttons heard twice', t.count('Got it') == 2)
        await pg.click('[data-a=wtaught]'); await pg.wait_for_timeout(500)
        check('test step', "Let's test it" in await V())
        await pg.click('[data-a=wtest]'); await pg.wait_for_timeout(3000)
        check('box sent Start with the learned code', dev('state')['frames'] >= 2)
        await pg.wait_for_timeout(4000)
        check('generator came on', dev('state')['on'])
        await pg.click('[data-a=wsyes]'); await pg.wait_for_timeout(3500)
        await pg.fill('#wName', 'Shop Predator'); await pg.click('[data-a=wdone]'); await pg.wait_for_timeout(1500)
        st = dev('state')
        check('generator added and in use', st['gens'] == ['Shop Predator'] and st['active'] == 0 and not st['setup'])
        await pg.wait_for_timeout(2500)
        check('test stop turned it off', not dev('state')['on'])

        # start and stop from Home
        await pg.goto(B + '/#home'); await pg.wait_for_timeout(1200)
        await pg.click('[data-a=start]'); await pg.wait_for_timeout(1500)
        check('Home shows Starting', 'Starting' in await pg.inner_text('#pill'))
        await pg.wait_for_timeout(16000)
        check('Home shows Running', 'Running' in await pg.inner_text('#pill'))
        await pg.click('[data-a=stop]'); await pg.wait_for_timeout(16000)
        check('stopped again', 'Off' in await pg.inner_text('#pill') and not dev('state')['on'])

        # charts: hour/day views fetch from the box
        await pg.click('[data-a=rng][data-v=h]'); await pg.wait_for_timeout(800)
        check('hour chart drawn', await pg.locator('#acx svg').count() == 1)
        await pg.click('[data-a=rng][data-v=m]')

        # settings: sentence input saves to the box
        await pg.goto(B + '/#prefs'); await pg.wait_for_timeout(1200)
        await pg.fill('[data-k=req_on_s]', '25'); await pg.press('[data-k=req_on_s]', 'Tab'); await pg.wait_for_timeout(1500)
        s = json.loads(urllib.request.urlopen(B + '/api/status').read())
        check('start delay saved on the box', s['cfg']['req_on_s'] == 25)
        await pg.fill('[data-k=ex_int_h]', '8.5'); await pg.press('[data-k=ex_int_h]', 'Tab'); await pg.wait_for_timeout(1500)
        s = json.loads(urllib.request.urlopen(B + '/api/status').read())
        check('exercise every 8.5 h saved as 510 min', s['cfg']['ex_int_m'] == 510)

        # PIN change needs both entries to match
        await pg.click('[data-a=pin]'); await pg.fill('#dIn', '4821'); await pg.fill('#dIn2', '4812'); await pg.click('#dOk')
        check('mismatched PIN refused', "don't match" in await pg.inner_text('#dErr'))
        await pg.fill('#dIn2', '4821'); await pg.click('#dOk'); await pg.wait_for_timeout(1500)
        s = json.loads(urllib.request.urlopen(B + '/api/status').read())
        check('PIN changed, still logged in', not s['pin_default'] and await pg.locator('#lockb').inner_text() in ('Lock', ' Lock'))

        # backup download
        async with pg.expect_download() as dl:
            await pg.click('[data-a=bkdl]')
        d = await dl.value
        path = await d.path(); data = json.load(open(path))
        check('backup downloads with the generator and its codes', data['type'] == 'GenAutoStart backup'
              and data['profiles']['list'][0]['rf']['mode'] == 'CLONE')

        # history page lists events
        await pg.goto(B + '/#history'); await pg.wait_for_timeout(1200)
        t = await V()
        check('history shows counts and events', 'Good starts' in t and 'ago' in t)
        check('no page errors', not [e for e in errs if 'favicon' not in e])
        if errs:
            print(errs[:5])
        await b.close()

try:
    asyncio.run(main())
finally:
    srv.terminate()
print('\nALL PASS' if ok else '\nSOME FAILED')
