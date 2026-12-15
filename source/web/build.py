# build.py - turns page.html into firmware/www.gz, the one file the controller serves as its web page.
#   python3 build.py
# Puts the Geist font (latin subset, 3 weights) and the icons the page uses into the page as data URLs, so it works
# on the box's own Wi-Fi with no internet, then gzips it. fonts/ holds the subsets:
#   geist-400/500/700.woff2  Geist (SIL OFL 1.1, Vercel), cut to the characters the page uses
#   icons.woff2 + icons.map  Tabler Icons outline (MIT), cut to the icons listed in icons.map (name codepoint)
# To use a new icon, add it to icons.map and rebuild icons.woff2 from @tabler/icons-webfont with pyftsubset
# (see the README in this folder).
import base64, gzip, os, re, sys

here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, '..', '..', 'firmware', 'www.gz')
page = open(os.path.join(here, 'page.html'), encoding='utf-8').read()
F = lambda n: base64.b64encode(open(os.path.join(here, 'fonts', n), 'rb').read()).decode()

icons = dict(l.split() for l in open(os.path.join(here, 'fonts', 'icons.map')) if l.strip())
used = sorted(set(re.findall(r'\bti-([a-z0-9]+(?:-[a-z0-9]+)*)', page)))
missing = [u for u in used if u not in icons]
if missing:
    sys.exit('icons used but not in fonts/icons.map: %s' % ', '.join(missing))

css = ''.join("@font-face{font-family:Geist;font-weight:%d;font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2')}"
              % (w, F('geist-%d.woff2' % w)) for w in (400, 500, 700))
css += ("@font-face{font-family:ti;src:url(data:font/woff2;base64,%s) format('woff2')}"
        ".ti{font-family:ti!important;font-style:normal;font-weight:normal;line-height:1;-webkit-font-smoothing:antialiased;display:inline-block}"
        % F('icons.woff2'))
css += ''.join('.ti-%s:before{content:"\\%s"}' % (u, icons[u]) for u in used)
html = page.replace('/*@@FONTS@@*/', css)
# light tidy: drop leading spaces on each line (the page is mostly template text; nothing depends on them)
html = '\n'.join(l.lstrip() for l in html.split('\n'))
data = gzip.compress(html.encode('utf-8'), 9, mtime=0)
open(out, 'wb').write(data)
print('%s: %d bytes (page %d, %d icons)' % (os.path.relpath(out), len(data), len(html), len(used)))
