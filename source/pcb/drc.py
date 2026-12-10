"""Copper rasters (incl. bottom GND pour with thermals), DRC (clearance by net class, mains isolation, shorts,
edge) and connectivity for the board. Raster resolution 0.025 mm."""
import json, math, sys
import numpy as np
from scipy import ndimage
import board as B

R = 0.025
NX = int(math.ceil(B.BOARD_W / R)) + 1
NY = int(math.ceil(B.BOARD_H / R)) + 1
X = np.arange(NX) * R
Y = np.arange(NY) * R
POUR_CLR, POUR_HV_CLR, THERM_GAP, SPOKE_W = 0.3, 0.6, 0.3, 0.45

routes = json.load(open('routes.json'))
pads = B.pads_world()
terms = B.terms_world()
allp = dict(pads); allp.update(terms)
nof = B.net_of()
for k, t in terms.items():
    nof[k] = t['net']
net_names = list(B.NETS)
NID = {n: i for i, n in enumerate(net_names)}
GND = NID['GND']
HV = {NID[n] for n in B.HV_NETS}
MAINS = {NID[n] for n in B.MAINS_NETS}
EXEMPT = {(NID[a], NID[b]) for a, b in B.LOW_DIFF}


def win(x0, y0, x1, y1):
    i0, i1 = max(int(x0 / R) - 1, 0), min(int(x1 / R) + 2, NX)
    j0, j1 = max(int(y0 / R) - 1, 0), min(int(y1 / R) + 2, NY)
    return i0, i1, j0, j1


def shape_seg(x0, y0, x1, y1, w):
    r = w / 2
    i0, i1, j0, j1 = win(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
    px = X[i0:i1, None]; py = Y[None, j0:j1]
    dx, dy = x1 - x0, y1 - y0; L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else np.clip(((px - x0) * dx + (py - y0) * dy) / L2, 0, 1)
    m = (px - (x0 + t * dx)) ** 2 + (py - (y0 + t * dy)) ** 2 <= r * r + 1e-9
    return (i0, i1, j0, j1), m


def shape_rect(cx, cy, w, h):
    i0, i1, j0, j1 = win(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    px = X[i0:i1, None]; py = Y[None, j0:j1]
    return (i0, i1, j0, j1), (np.abs(px - cx) <= w / 2 + 1e-9) & (np.abs(py - cy) <= h / 2 + 1e-9)


def shape_pad(p, expand=0.0):
    w, h = p['w'] + 2 * expand, p['h'] + 2 * expand
    if p['sh'] == 'C':
        return shape_seg(p['x'], p['y'], p['x'], p['y'], w)
    if p['sh'] == 'R':
        return shape_rect(p['x'], p['y'], w, h)
    if w >= h:
        d = (w - h) / 2; return shape_seg(p['x'] - d, p['y'], p['x'] + d, p['y'], h)
    d = (h - w) / 2; return shape_seg(p['x'], p['y'] - d, p['x'], p['y'] + d, w)


class Layer:
    def __init__(self):
        self.id = np.full((NX, NY), -1, np.int16)
        self.shorts = []

    def add(self, nid, shp):
        (i0, i1, j0, j1), m = shp
        sub = self.id[i0:i1, j0:j1]
        c = m & (sub >= 0) & (sub != nid)
        if c.any():
            a, b = np.argwhere(c)[0]
            self.shorts.append((nid, int(sub[a, b]), (i0 + a) * R, (j0 + b) * R))
        sub[m] = nid


def build():
    L = [Layer(), Layer()]
    for k, p in allp.items():
        nid = NID.get(nof.get(k), 900 + list(allp).index(k))
        for l in p['layers']:
            L[0 if l == 'T' else 1].add(nid, shape_pad(p))
    for s in B.stubs_world():
        for a, b in zip(s['pts'], s['pts'][1:]):
            L[s['layer']].add(NID[s['net']], shape_seg(a[0], a[1], b[0], b[1], s['w']))
    for s in routes['segments']:
        L[s['layer']].add(NID[s['net']], shape_seg(s['x0'], s['y0'], s['x1'], s['y1'], s['w']))
    for v in routes['vias']:
        for l in (0, 1):
            L[l].add(NID[v['net']], shape_seg(v['x'], v['y'], v['x'], v['y'], B.VIA_D))
    # ---- bottom GND pour
    bot = L[1].id
    other = (bot >= 0) & (bot != GND)
    hvm = np.isin(bot, list(HV))
    mm = np.isin(L[0].id, list(MAINS)) | np.isin(bot, list(MAINS))
    d_o = ndimage.distance_transform_edt(~other) * R
    d_h = ndimage.distance_transform_edt(~hvm) * R
    d_m = ndimage.distance_transform_edt(~mm) * R
    ok = (d_o >= POUR_CLR + R) & (d_h >= POUR_HV_CLR + R) & (d_m >= B.MAINS_CLR + 0.3)
    pour = ok.copy()
    e = int(0.5 / R)
    pour[:e, :] = pour[-e:, :] = False; pour[:, :e] = pour[:, -e:] = False
    for (x, y, d) in B.npth_world():
        _, m = shp = shape_seg(x, y, x, y, d + 1.0); (i0, i1, j0, j1) = shp[0]; pour[i0:i1, j0:j1] &= ~m
    for (x0, y0, x1, y1) in B.SLOTS + [B.ANTENNA_KEEPOUT]:
        (i0, i1, j0, j1), m = shape_rect((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0 + 1.0, y1 - y0 + 1.0)
        pour[i0:i1, j0:j1] &= ~m
    # thermal relief around through-hole GND pads (vias and SMD stitches connect solidly)
    for k in B.NETS['GND']:
        p = pads[k]
        if not p['drill']:
            continue
        (i0, i1, j0, j1), m = shape_pad(p, THERM_GAP)
        pour[i0:i1, j0:j1] &= ~m
        Ls = max(p['w'], p['h']) / 2 + THERM_GAP + 0.4
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            (i0, i1, j0, j1), m = shape_seg(p['x'], p['y'], p['x'] + dx * Ls, p['y'] + dy * Ls, SPOKE_W)
            pour[i0:i1, j0:j1] |= m & ok[i0:i1, j0:j1]
    gm = bot == GND
    lab, n = ndimage.label(gm | pour)
    keep = set(np.unique(lab[gm])) - {0}
    pour = np.isin(lab, list(keep)) & pour & ~gm
    bot[pour] = GND
    return L, pour


def nm(i):
    return net_names[i] if 0 <= i < len(net_names) else f'NC{i}'


def drc(L):
    problems = []
    for l in (0, 1):
        for (a, b, x, y) in L[l].shorts:
            problems.append(f'SHORT layer {l}: {nm(a)} / {nm(b)} at {x:.2f},{y:.2f}')
        idarr = L[l].id
        worst = 99
        for nid in np.unique(idarr):
            if nid < 0:
                continue
            m = idarr == nid
            ii, jj = np.nonzero(m)
            pad_ = int(1.0 / R)
            i0, i1 = max(ii.min() - pad_, 0), min(ii.max() + pad_, NX)
            j0, j1 = max(jj.min() - pad_, 0), min(jj.max() + pad_, NY)
            sub = idarr[i0:i1, j0:j1]
            oth = (sub >= 0) & (sub != nid)
            if not oth.any():
                continue
            d = ndimage.distance_transform_edt(~oth) * R
            mm_ = m[i0:i1, j0:j1]
            dm = d[mm_].min() - R
            req = B.CLR - R
            if dm < req:
                k = np.argmin(np.where(mm_, d, 1e9)); a, b = np.unravel_index(k, d.shape)
                problems.append(f'CLEARANCE layer {l} {nm(nid)} {dm:.3f} mm at {(a+i0)*R:.2f},{(b+j0)*R:.2f}')
            if dm < worst:
                k = np.argmin(np.where(mm_, d, 1e9)); a, b = np.unravel_index(k, d.shape)
                wloc = (nm(nid), (a + i0) * R, (b + j0) * R)
            worst = min(worst, dm)
            if nid in HV:
                oth2 = oth & ~np.isin(sub, list(HV))
                if oth2.any():
                    d2 = (ndimage.distance_transform_edt(~oth2) * R)[mm_].min() - R
                    if d2 < B.HV_CLR - R:
                        problems.append(f'HV clearance {nm(nid)} {d2:.3f} on layer {l}')
        print(f'layer {l}: min clearance {worst:.3f} mm (rule {B.CLR}) at {wloc}')
        mains_any = np.isin(idarr, list(MAINS))
        lv_any = (idarr >= 0) & ~mains_any
        if mains_any.any():
            d = ndimage.distance_transform_edt(~mains_any) * R
            dm = d[lv_any].min() - R
            print(f'layer {l}: mains-to-low-voltage {dm:.2f} mm (rule {B.MAINS_CLR})')
            if dm < B.MAINS_CLR - R:
                problems.append(f'MAINS-LV clearance {dm:.2f} on layer {l}')
            for a in MAINS:
                ma = idarr == a
                if not ma.any():
                    continue
                oth = np.isin(idarr, [b for b in MAINS if b != a and (a, b) not in EXEMPT])
                if oth.any():
                    dd = (ndimage.distance_transform_edt(~oth) * R)[ma].min() - R
                    if dd < B.MAINS_MAINS_CLR - R:
                        problems.append(f'MAINS-MAINS {nm(a)} {dd:.2f} on layer {l}')
    # board-edge clearance for routed copper
    for s in routes['segments']:
        for (x, y) in ((s['x0'], s['y0']), (s['x1'], s['y1'])):
            e = min(x, y, B.BOARD_W - x, B.BOARD_H - y) - s['w'] / 2
            if e < 0.3:
                problems.append(f'EDGE {s["net"]} {e:.2f} mm at {x:.2f},{y:.2f}')
    # connectivity
    parent = {}
    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def union(a, b):
        parent[find(a)] = find(b)
    lab = [{}, {}]
    def comp(l, nid, x, y):
        if nid not in lab[l]:
            lab[l][nid] = ndimage.label(L[l].id == nid)[0]
        return (l, nid, int(lab[l][nid][int(round(x / R)), int(round(y / R))]))
    for k, p in allp.items():
        if k in nof and len(p['layers']) == 2:
            nid = NID[nof[k]]
            union(comp(0, nid, p['x'], p['y']), comp(1, nid, p['x'], p['y']))
    for v in routes['vias']:
        nid = NID[v['net']]
        union(comp(0, nid, v['x'], v['y']), comp(1, nid, v['x'], v['y']))
    for n, pl in B.NETS.items():
        nid = NID[n]
        def c0(p):
            q = allp[p]; l = 0 if 'T' in q['layers'] else 1
            return find(comp(l, nid, q['x'], q['y']))
        roots = {}
        for p in pl:
            roots.setdefault(c0(p), []).append(p)
        if len(roots) != 1 or 0 in [k[2] for k in roots]:
            problems.append(f'OPEN net {n}: {list(roots.values())}')
    return problems


if __name__ == '__main__':
    L, pour = build()
    np.save('pour.npy', pour[::2, ::2])
    np.save('id_top.npy', L[0].id[::2, ::2]); np.save('id_bot.npy', L[1].id[::2, ::2])
    probs = drc(L)
    print('\n'.join(probs) if probs else 'DRC + connectivity: PASS')
