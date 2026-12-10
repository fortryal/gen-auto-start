"""Build one file's section of the Firmware Walkthrough from its spec: the code is cut from the real file by line
range, so the doc always shows the code exactly as it is. Stops if a non-blank line isn't covered by a block or
is in two blocks (so a code change can't slip past unexplained).
Usage: python3 build.py main      (firmware folder from $FW, default the repository's firmware/ folder)"""
import os, sys, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.environ.get('FW', os.path.join(HERE, '..', '..', 'firmware'))
name = sys.argv[1]
spec = importlib.util.spec_from_file_location('s', os.path.join(HERE, 'spec_%s.py' % name))
S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
src = open(os.path.join(FW, name + '.py')).read().split('\n')
if src and src[-1] == '':
    src = src[:-1]
covered = set()
out = ['## %s.py' % name, '', S.INTRO.strip(), '']
for i, (title, a, b, text) in enumerate(S.BLOCKS, 1):
    for n in range(a, b + 1):
        if n in covered:
            sys.exit('line %d in two blocks' % n)
        covered.add(n)
    code = '\n'.join(src[a - 1:b]).rstrip()
    out += ['**%d. %s** (lines %d–%d)' % (i, title, a, b), '', '```python', code, '```', '', text.strip(), '']
miss = [n for n in range(1, len(src) + 1) if n not in covered and src[n - 1].strip()]
if miss:
    sys.exit('lines not covered: %s' % miss[:40])
open(os.path.join(HERE, name + '.md'), 'w').write('\n'.join(out).rstrip() + '\n')
print(name, len(src), 'lines,', len(S.BLOCKS), 'blocks')
