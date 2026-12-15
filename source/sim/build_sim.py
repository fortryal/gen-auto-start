# build_sim.py - turns simulator.html into docs/simulator.html, with the Geist font and the icons put inside the file
# (from source/web/fonts, the same subsets as the controller's page) so it works when downloaded and opened offline.
# Only the screen's pixel font (Press Start 2P) still comes from Google Fonts; offline the screen falls back to a
# plain monospace font.
#   python3 build_sim.py
import base64, os, re, sys

here = os.path.dirname(os.path.abspath(__file__))
fonts = os.path.join(here, '..', 'web', 'fonts')
out = os.path.join(here, '..', '..', 'docs', 'simulator.html')
s = open(os.path.join(here, 'simulator.html'), encoding='utf-8').read()
F = lambda n: base64.b64encode(open(os.path.join(fonts, n), 'rb').read()).decode()

icons = dict(l.split() for l in open(os.path.join(fonts, 'icons.map')) if l.strip())
used = sorted(set(re.findall(r'\bti-([a-z0-9]+(?:-[a-z0-9]+)*)', s)))
missing = [u for u in used if u not in icons]
if missing:
    sys.exit('icons used but not in fonts/icons.map: %s' % ', '.join(missing))
css = ''.join("@font-face{font-family:Geist;font-weight:%d;font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2')}"
              % (w, F('geist-%d.woff2' % w)) for w in (400, 500, 700))
css += ("@font-face{font-family:ti;src:url(data:font/woff2;base64,%s) format('woff2')}"
        ".ti{font-family:ti!important;font-style:normal;font-weight:normal;line-height:1;-webkit-font-smoothing:antialiased;display:inline-block}"
        % F('icons.woff2'))
css += ''.join('.ti-%s:before{content:"\\%s"}' % (u, icons[u]) for u in used)

links = re.findall(r'<link[^>]+(?:fonts\.googleapis|tabler-icons)[^>]*>\n?', s)
if len(links) < 2:
    sys.exit('font links not found in simulator.html')
s = s.replace(links[0], '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Press+Start+2P&display=swap">\n', 1)
for l in links[1:]:
    s = s.replace(l, '')
s = s.replace('</head>', '<style>%s</style>\n</head>' % css, 1)
s = re.sub(r'<link rel="preconnect"[^>]*>\n?', '', s)
open(out, 'w', encoding='utf-8').write(s)
print('%s: %d bytes, %d icons' % (os.path.relpath(out), len(s), len(used)))
