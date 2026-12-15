"""Pictures for the 1.1.0 user manual, made from the real firmware on the test bench:
web page screenshots (phone size) and front-panel screens (from test_panel.py's pictures), saved to docs/images/.
  python3 manual_shots.py        (needs Playwright with Chromium, Pillow)"""
import os, sys, json, subprocess, time, urllib.request, asyncio
from PIL import Image, ImageDraw, ImageFont
from playwright.async_api import async_playwright

here = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(here, '..', '..', 'docs', 'images')
PORT = 8812
B = 'http://localhost:%d' % PORT
import gzip
PAGE = '/tmp/gas_shots_page.html'          # the built page (fonts and icons inside), as the box serves it
open(PAGE, 'wb').write(gzip.decompress(open(os.path.join(here, '..', '..', 'firmware', 'www.gz'), 'rb').read()))
env = dict(os.environ, GAS_PAGE=PAGE, GAS_PORT=str(PORT), GAS_DIR='/tmp/gas_shots', GAS_FRESH='1', GAS_SPEED='1')
srv = subprocess.Popen([sys.executable, os.path.join(here, 'devserver.py')], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(50):
    try:
        urllib.request.urlopen(B + '/dev/state'); break
    except Exception:
        time.sleep(0.2)
dev = lambda p: json.loads(urllib.request.urlopen(B + '/dev/' + p).read())


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={'width': 400, 'height': 860}, device_scale_factor=2)

        async def shot(name, full=False, clip_h=None):
            await pg.wait_for_timeout(400)
            if clip_h:
                await pg.screenshot(path=os.path.join(IMG, name), clip={'x': 0, 'y': 0, 'width': 400, 'height': clip_h})
            else:
                await pg.screenshot(path=os.path.join(IMG, name), full_page=full)
            print('saved', name)

        async def pin(code='1234'):
            if await pg.locator('#dIn').is_visible():
                await pg.fill('#dIn', code); await pg.click('#dOk'); await pg.wait_for_timeout(600)

        await pg.goto(B + '/'); await pg.wait_for_timeout(1500)
        await shot('web_blank.png')
        # guided setup: Predator, teach its fob, test, name
        await pg.click('[data-a=addhome]'); await pin(); await pg.wait_for_timeout(400)
        await shot('web_add_make.png')
        await pg.click('[data-a=wmake][data-v=pred]'); await pg.wait_for_timeout(800)
        for k in range(4):
            await pg.click('[data-a=wlisten]'); await pg.wait_for_timeout(2600)
        await shot('web_add_teach.png')
        await pg.click('[data-a=wtaught]'); await pg.wait_for_timeout(500)
        await pg.click('[data-a=wtest]'); await pg.wait_for_timeout(7000)
        await shot('web_add_test.png')
        await pg.click('[data-a=wsyes]'); await pg.wait_for_timeout(3500)
        await pg.fill('#wName', 'Shop Predator'); await pg.click('[data-a=wdone]'); await pg.wait_for_timeout(1500)
        # change the PIN and the box Wi-Fi password (as Settings does) so Home has no warnings
        for body in ({'web_pin': '4821'}, {'ap_pass': 'barn-gen-42'}):
            await pg.evaluate("b => fetch('/api/set', {method: 'POST', body: JSON.stringify(b)})", body)
            await pg.wait_for_timeout(400)
        # inverter asks: start delay, start, running
        dev('req?on=1')
        await pg.goto(B + '/#home'); await pg.wait_for_timeout(1000)
        await pin('4821')
        await pg.wait_for_timeout(5000)
        await shot('web_home_waiting.png', clip_h=520)
        await pg.wait_for_timeout(40000)
        await shot('web_home_running.png', full=True)
        await pg.goto(B + '/#gens'); await pg.wait_for_timeout(1200)
        await shot('web_generators.png')
        await pg.locator('[data-a=gopen]').first.click()
        await pg.wait_for_timeout(800)
        await shot('web_generator.png', full=True)
        await pg.goto(B + '/#prefs'); await pg.wait_for_timeout(1200)
        await shot('web_settings.png', full=True)
        dev('req?on=0')
        await pg.wait_for_timeout(30000)
        await pg.goto(B + '/#history'); await pg.wait_for_timeout(1200)
        await shot('web_history.png', full=True)
        await b.close()

try:
    asyncio.run(main())
finally:
    srv.terminate()

# front panel: test_panel.py saves each screen to /tmp/panel_*.png; put chosen ones side by side, with captions
subprocess.run([sys.executable, os.path.join(here, 'test_panel.py')], stdout=subprocess.DEVNULL)


def sheet(out, names, cols=3, scale=3):
    ims = [(Image.open('/tmp/panel_%s.png' % n).convert('RGB'), cap) for n, cap in names]
    w, h = ims[0][0].size
    w, h = w * scale // (w // 128 or 1) if w < 300 else w, h * scale // (h // 64 or 1) if h < 300 else h
    pad, capw = 30, 40
    rows = (len(ims) + cols - 1) // cols
    W, H = cols * (w + pad) + pad, rows * (h + pad + capw) + pad
    S = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(S)
    try:
        f = ImageFont.truetype('DejaVuSans.ttf', 30)
    except OSError:
        f = ImageFont.load_default()
    for i, (im, cap) in enumerate(ims):
        x, y = pad + (i % cols) * (w + pad), pad + (i // cols) * (h + pad + capw)
        S.paste(im.resize((w, h), Image.NEAREST), (x, y))
        d.text((x, y + h + 4), cap, fill=(60, 60, 60), font=f)
    S.save(os.path.join(IMG, out)); print('saved', out)


sheet('panel_home.png', [('blank', 'Status: no generator yet'), ('running', 'Status: running'), ('alarm', 'Status: alarm'),
                         ('history', 'History'), ('about', 'About'), ('status_manual', 'Status in Manual')])
sheet('panel_menu.png', [('menu_blank', 'The menu'), ('didstart', 'Start asks first'), ('gen', 'A generator'),
                         ('timing', 'Its timing'), ('thisbox', 'Settings: This box'), ('edit', 'Changing a setting')])
sheet('panel_add.png', [('add_make', '1. Which generator?'), ('teach', '2. Teach the remote'), ('teach_done', '3. Both buttons heard'),
                        ('test', '4. Test it'), ('done', '5. Added'), ('code', 'Reset: dial the code')])
