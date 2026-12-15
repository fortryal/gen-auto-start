"""Build docs/GenAutoStart_firmware_walkthrough.pdf: every firmware file's section (build.py, cut from the real
code), with the overview and the files the controller keeps, printed through Chromium (Playwright).
  python3 make_pdf.py
Needs: pip install markdown pygments playwright && playwright install chromium"""
import os, sys, subprocess, asyncio
import markdown
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
FILES = ['main', 'gas_core', 'gas_hw', 'gas_ui', 'gas_web', 'rf_proto', 'cc1101']
VERSION = 'unknown'
for ln in open(os.path.join(ROOT, 'firmware', 'gas_core.py')):
    if ln.startswith('VERSION'):
        VERSION = ln.split('"')[1]

for f in FILES:                                   # stops here if any code line isn't explained
    subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), f], check=True)

# How the files fit together: one pass of the main loop
FLOW = '''
<svg viewBox="0 0 720 380" xmlns="http://www.w3.org/2000/svg" font-family="DM Sans, sans-serif" font-size="13">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
<path d="M0,0 L10,5 L0,10 z" fill="#555"/></marker></defs>
<g stroke="#555" stroke-width="1.4" fill="none" marker-end="url(#a)">
<path d="M290 150 L150 150 L150 112"/><path d="M290 175 L150 175 L150 238"/>
<path d="M430 150 L570 150 L570 112"/><path d="M430 175 L570 175 L570 238"/>
<path d="M360 128 L360 92"/>
<path d="M150 290 L150 322"/><path d="M95 290 L95 322"/>
<path d="M570 290 L570 322"/>
<path d="M360 200 L360 322"/>
</g>
<g stroke="#222" stroke-width="1.2">
<rect x="290" y="128" width="140" height="72" rx="8" fill="#ff5a1f"/>
<rect x="290" y="40" width="140" height="52" rx="8" fill="#fff3ec"/>
<rect x="60" y="60" width="180" height="52" rx="8" fill="#eef3ff"/>
<rect x="60" y="238" width="180" height="52" rx="8" fill="#eef3ff"/>
<rect x="480" y="60" width="180" height="52" rx="8" fill="#eefaf0"/>
<rect x="480" y="238" width="180" height="52" rx="8" fill="#eefaf0"/>
<rect x="30" y="322" width="100" height="44" rx="8" fill="#f4f4f6"/>
<rect x="140" y="322" width="100" height="44" rx="8" fill="#f4f4f6"/>
<rect x="500" y="322" width="140" height="44" rx="8" fill="#f4f4f6"/>
<rect x="262" y="322" width="196" height="44" rx="8" fill="#f4f4f6"/>
</g>
<g text-anchor="middle" fill="#1d1d1f">
<text x="360" y="158" font-weight="700" fill="#fff">main.py</text><text x="360" y="176" fill="#fff" font-size="11">the loop, ~100× a second</text>
<text x="360" y="62" font-weight="700">gas_core.py</text><text x="360" y="80" font-size="11">2. decides (Controller.tick)</text>
<text x="150" y="82" font-weight="700">gas_hw.py</text><text x="150" y="100" font-size="11">1. reads inputs, 3. acts</text>
<text x="150" y="260" font-weight="700">gas_hw.py · Radio</text><text x="150" y="278" font-size="11">sends the remote code</text>
<text x="570" y="82" font-weight="700">gas_ui.py</text><text x="570" y="100" font-size="11">4. screen, knob, BACK</text>
<text x="570" y="260" font-weight="700">gas_web.py</text><text x="570" y="278" font-size="11">5. Wi-Fi, page, JSON API</text>
<text x="80" y="349" font-weight="700">rf_proto.py</text>
<text x="190" y="349" font-weight="700">cc1101.py</text>
<text x="570" y="342" font-weight="700">www.gz</text><text x="570" y="358" font-size="11">the web page</text>
<text x="360" y="342" font-weight="700">files on flash</text><text x="360" y="358" font-size="11">config, profiles, stats, history, log</text>
</g>
</svg>'''

INTRO = '''
<header class="cover">
<h1>GenAutoStart – Firmware Walkthrough</h1>
<p class="for">For Firmware %s on PCB Rev A</p>
<p>Every line of the seven firmware files, in blocks, with what each block does. The code is cut from the files in the repository's <code>firmware/</code> folder by <code>source/walkthrough/build.py</code>, which stops if a line isn't explained, so the two can't drift apart.</p>
<nav class="toc"><ol>
<li><a href="#flow">How the files fit together</a></li><li><a href="#files">Files the controller keeps</a></li>
%s
</ol></nav>
</header>
<section id="flow"><h2>How the files fit together</h2>
%s
<p>Each pass, <code>main.py</code> reads the board through <code>gas_hw</code>, hands the inputs to <code>gas_core</code> to decide, then acts through <code>gas_hw</code>, which uses <code>rf_proto</code> and <code>cc1101</code> to send the remote code. It then updates the screen through <code>gas_ui</code> and answers the web page through <code>gas_web</code>, which sends the page itself (<code>www.gz</code>) and answers its questions with data. The panel and the web page also call back into <code>main.py</code> for actions such as switching generator, the guided setup or saving settings. Only <code>main.py</code> writes the files on flash.</p>
</section>
'''
CSS = '''
pre { background: #f6f6f8; border: 1px solid #e4e4e8; border-radius: 4px; padding: 6pt 8pt; font: 8pt/1.35 "DejaVu Sans Mono", monospace;
      white-space: pre-wrap; word-break: break-all; margin: 4pt 0 8pt; }
pre code { background: none; padding: 0; font: inherit; }
section.file > p > strong:first-child { color: #b23d0c; }
section.file h2 { break-before: page; }
'''

md = markdown.Markdown(extensions=['tables', 'fenced_code', 'codehilite'],
                       extension_configs={'codehilite': {'noclasses': True, 'pygments_style': 'friendly', 'guess_lang': False}})
parts = []
files_md = open(os.path.join(HERE, 'files.md')).read()
parts.append('<section id="files" class="file">%s</section>' % md.reset().convert(files_md))
for f in FILES:
    parts.append('<section id="%s" class="file">%s</section>' % (f, md.reset().convert(open(os.path.join(HERE, f + '.md')).read())))
toc = ''.join('<li><a href="#%s">%s.py</a></li>' % (f, f) for f in FILES)
html = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>GenAutoStart – Firmware Walkthrough</title>'
        '<link rel="stylesheet" href="../manual/manual.css"><style>%s</style></head><body>%s%s</body></html>'
        % (CSS, INTRO % (VERSION, toc, FLOW), ''.join(parts)))
page = os.path.join(HERE, 'walkthrough.html')
open(page, 'w').write(html)

FOOT = ('<div style="width:100%;font:8px sans-serif;color:#888;padding:0 18mm;display:flex;justify-content:space-between">'
        '<span>GenAutoStart firmware walkthrough · Firmware @V</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page()
        await pg.goto('file://' + page)
        await pg.wait_for_timeout(500)
        out = os.path.join(ROOT, 'docs', 'GenAutoStart_firmware_walkthrough.pdf')
        await pg.pdf(path=out, format='Letter', print_background=True, display_header_footer=True,
                     header_template='<span></span>', footer_template=FOOT.replace('@V', VERSION),
                     margin={'top': '18mm', 'bottom': '20mm', 'left': '18mm', 'right': '18mm'})
        await b.close()
        print('saved', os.path.relpath(out))

asyncio.run(main())
