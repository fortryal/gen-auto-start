"""Exact two-layer netlist check of the Gerber + drill files against board.NETS: every net in one piece, no two
nets sharing a piece. Copper only joins where it really overlaps or touches (no pixel rounding).
usage (run in the pcb folder): gbr_netcheck.py PREFIX   e.g. gerbers/GenAutoStart_RevA-"""
import sys, re
sys.path.insert(0, '/home/claude/gas/tools'); sys.path.insert(0, '.')
import gbr_connect as C
import board as B
pfx = sys.argv[1]
top = C.parse(pfx + 'F_Cu.gtl'); bot = C.parse(pfx + 'B_Cu.gbl')
prims = top + bot; nT = len(top)
fT = C.components(top); fB = C.components(bot)
f = lambda i: fT(i) if i < nT else nT + fB(i - nT)
par = {}
def F(i):
    i = f(i)
    while par.get(i, i) != i: i = par[i]
    return i
def piece(layer, x, y):
    rng = range(0, nT) if layer == 0 else range(nT, len(prims))
    for i in rng:
        if C.dist(prims[i], ('cap', x, y, x, y, 0)) <= C.EPS: return F(i)
    return None
# plated holes join the two layers
t = open(pfx + 'PTH.drl').read()
sc = 1.0
holes = [(float(a), float(b)) for a, b in re.findall(r'X(-?[\d.]+)Y(-?[\d.]+)', t)]
for x, y in holes:
    a, b = piece(0, x, y), piece(1, x, y)
    if a is not None and b is not None and a != b:
        while par.get(a, a) != a: a = par[a]
        par[a] = b
pw = B.pads_world(); bad = 0; owner = {}
for net, pins in B.NETS.items():
    ps = set()
    for k in pins:
        p = pw[k]; L = 0 if 'T' in p['layers'] else 1
        c = piece(0, p['x'], p['y']) if L == 0 else piece(1, p['x'], p['y'])
        if c is None: c = piece(1, p['x'], p['y'])
        ps.add(c)
    if len(ps) != 1 or None in ps:
        bad += 1; print('OPEN  ', net, len(ps), 'pieces')
    for c in ps:
        if c in owner and owner[c] != net: bad += 1; print('SHORT ', net, '<->', owner[c])
        owner[c] = net
print('holes', len(holes), 'nets', len(B.NETS), '->', 'PASS' if not bad else '%d problems' % bad)
