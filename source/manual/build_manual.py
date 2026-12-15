"""Print the manuals in this folder to PDF in docs/ (Chromium through Playwright, US Letter, page numbers).
  python3 build_manual.py               (all)    python3 build_manual.py user_manual
Pictures come from docs/images; run source/tests/manual_shots.py first to refresh the web page and panel ones.
Also makes web_settings_top.png (the top of the Settings page) from web_settings.png."""
import os, sys, asyncio
from PIL import Image
from playwright.async_api import async_playwright

here = os.path.dirname(os.path.abspath(__file__))
docs = os.path.join(here, '..', '..', 'docs')
img = os.path.join(docs, 'images')
DOCS = {'user_manual': 'GenAutoStart_user_manual.pdf', 'build_guide': 'GenAutoStart_build_guide.pdf'}

s = os.path.join(img, 'web_settings.png')
if os.path.exists(s):
    im = Image.open(s)
    im.crop((0, 0, im.size[0], min(im.size[1], 2300))).save(os.path.join(img, 'web_settings_top.png'))

FOOT = ('<div style="width:100%;font:8px sans-serif;color:#888;padding:0 18mm;display:flex;justify-content:space-between">'
        '<span>GenAutoStart @T · Firmware 1.1.0</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')


async def main(names):
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page()
        for n in names:
            await pg.goto('file://' + os.path.join(here, n + '.html'))
            await pg.wait_for_timeout(500)
            title = n.replace('_', ' ')
            out = os.path.join(docs, DOCS[n])
            await pg.pdf(path=out, format='Letter', print_background=True, display_header_footer=True,
                         header_template='<span></span>', footer_template=FOOT.replace("@T", title),
                         margin={'top': '18mm', 'bottom': '20mm', 'left': '18mm', 'right': '18mm'})
            print('saved', os.path.relpath(out))
        await b.close()

asyncio.run(main(sys.argv[1:] or list(DOCS)))
