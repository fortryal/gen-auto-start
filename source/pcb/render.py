"""Independent Gerber/Excellon reader -> rasters; compare copper with the DRC rasters; render a top-view image."""
import re, sys, numpy as np
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path
import board as B

R = 0.05
NX, NY = int(np.ceil(B.BOARD_W / R)) + 1, int(np.ceil(B.BOARD_H / R)) + 1
X = (np.arange(NX) * R)[:, None]; Y = (np.arange(NY) * R)[None, :]
PFX = 'gerbers/GenAutoStart_RevA-'


def stamp(img, kind, w, h, x, y, val):
    i0, i1 = max(int((x - w) / R) - 1, 0), min(int((x + w) / R) + 2, NX)
    j0, j1 = max(int((y - h) / R) - 1, 0), min(int((y + h) / R) + 2, NY)
    px, py = X[i0:i1] - x, Y[:, j0:j1] - y
    if kind == 'C':
        m = px ** 2 + py ** 2 <= (w / 2) ** 2 + 1e-9
    elif kind == 'R':
        m = (np.abs(px) <= w / 2 + 1e-9) & (np.abs(py) <= h / 2 + 1e-9)
    else:
        if w >= h:
            d = (w - h) / 2; qx = np.clip(px, -d, d); m = (px - qx) ** 2 + py ** 2 <= (h / 2) ** 2 + 1e-9
        else:
            d = (h - w) / 2; qy = np.clip(py, -d, d); m = px ** 2 + (py - qy) ** 2 <= (w / 2) ** 2 + 1e-9
    img[i0:i1, j0:j1][m] = val


def seg(img, x0, y0, x1, y1, w, val):
    r = w / 2
    i0, i1 = max(int((min(x0, x1) - r) / R) - 1, 0), min(int((max(x0, x1) + r) / R) + 2, NX)
    j0, j1 = max(int((min(y0, y1) - r) / R) - 1, 0), min(int((max(y0, y1) + r) / R) + 2, NY)
    px = X[i0:i1] + 0 * Y[:, j0:j1]; py = Y[:, j0:j1] + 0 * X[i0:i1]
    dx, dy = x1 - x0, y1 - y0; L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else np.clip(((px - x0) * dx + (py - y0) * dy) / L2, 0, 1)
    img[i0:i1, j0:j1][(px - x0 - t * dx) ** 2 + (py - y0 - t * dy) ** 2 <= r * r + 1e-9] = val


def gerber(fn):
    img = np.zeros((NX, NY), bool)
    txt = open(fn).read()
    ap = {}
    for m in re.finditer(r'%ADD(\d+)([CRO]),([\d.]+)(?:X([\d.]+))?\*%', txt):
        w = float(m.group(3)); ap[int(m.group(1))] = (m.group(2), w, float(m.group(4)) if m.group(4) else w)
    cur = None; x = y = 0; pol = True; region = None
    for cmd in re.findall(r'(?:%LP[DC]\*%)|(?:G3[67]\*)|(?:D\d+\*)|(?:X-?\d+Y-?\d+D0[123]\*)', txt):
        if cmd.startswith('%LP'):
            pol = cmd[3] == 'D'; continue
        if cmd == 'G36*':
            region = []; continue
        if cmd == 'G37*':
            p = Path(region); xs0 = [q[0] for q in region]; ys0 = [q[1] for q in region]
            i0, i1 = max(int(min(xs0) / R) - 1, 0), min(int(max(xs0) / R) + 2, NX)
            j0, j1 = max(int(min(ys0) / R) - 1, 0), min(int(max(ys0) / R) + 2, NY)
            gx, gy = np.meshgrid(np.arange(i0, i1) * R, np.arange(j0, j1) * R, indexing='ij')
            if gx.size:
                ins = p.contains_points(np.c_[gx.ravel(), gy.ravel()], radius=1e-9).reshape(gx.shape)
                img[i0:i1, j0:j1][ins] = pol
            region = None; continue
        m = re.match(r'D(\d+)\*', cmd)
        if m:
            cur = ap.get(int(m.group(1))); continue
        m = re.match(r'X(-?\d+)Y(-?\d+)D0([123])', cmd)
        nx_, ny_, op = int(m.group(1)) / 1e6, int(m.group(2)) / 1e6, m.group(3)
        if region is not None:
            region.append((nx_, ny_)); x, y = nx_, ny_; continue
        if op == '3':
            stamp(img, cur[0], cur[1], cur[2], nx_, ny_, pol)
        elif op == '1':
            seg(img, x, y, nx_, ny_, cur[1], pol)
        x, y = nx_, ny_
    return img


def drills(fn):
    tools, holes, t = {}, [], None
    for line in open(fn):
        line = line.strip()
        m = re.match(r'T(\d+)C([\d.]+)', line)
        if m:
            tools[int(m.group(1))] = float(m.group(2)); continue
        m = re.match(r'T(\d+)$', line)
        if m:
            t = int(m.group(1)); continue
        m = re.match(r'X([\d.-]+)Y([\d.-]+)(?:G85X([\d.-]+)Y([\d.-]+))?', line)
        if m and t:
            x0, y0 = float(m.group(1)), float(m.group(2))
            x1, y1 = (float(m.group(3)), float(m.group(4))) if m.group(3) else (x0, y0)
            holes.append((x0, y0, x1, y1, tools[t]))
    return holes


if __name__ == '__main__':
    top, bot = gerber(PFX + 'F_Cu.gtl'), gerber(PFX + 'B_Cu.gbl')
    idt, idb = np.load('id_top.npy') >= 0, np.load('id_bot.npy') >= 0
    for nm_, a, b in (('top', top, idt), ('bottom', bot, idb)):
        n = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
        a, b = a[:n[0], :n[1]], b[:n[0], :n[1]]
        diff = a ^ b
        core = diff & ~ndi_edge(a) if False else diff
        e = np.zeros_like(a)
        from scipy import ndimage
        edge = (ndimage.binary_dilation(a) ^ ndimage.binary_erosion(a)) | (ndimage.binary_dilation(b) ^ ndimage.binary_erosion(b))
        print(f'{nm_}: gerber {a.sum()} px, DRC raster {b.sum()} px, differing away from edges: {(diff & ~edge).sum()} px')
    mask_t, silk, paste = gerber(PFX + 'F_Mask.gts'), gerber(PFX + 'F_Silkscreen.gto'), gerber(PFX + 'F_Paste.gtp')
    edge = gerber(PFX + 'Edge_Cuts.gm1')
    holes = drills(PFX + 'PTH.drl') + drills(PFX + 'NPTH.drl')
    img = np.zeros((NY, NX, 3)) + np.array([0.06, 0.30, 0.16])
    t = top.T
    img[t] = [0.10, 0.42, 0.22]
    img[mask_t.T] = [0.85, 0.72, 0.35]                  # exposed pads (HASL)
    img[silk.T & ~mask_t.T] = [0.96, 0.96, 0.96]
    img[edge.T] = [0.9, 0.9, 0.2]
    img = img[::-1]
    out = sys.argv[1] if len(sys.argv) > 1 else 'board_top_render.png'
    fig = plt.figure(figsize=(NX / 100, NY / 100), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1]); ax.imshow(img, interpolation='nearest'); ax.axis('off')
    for (x0, y0, x1, y1, d) in holes:
        if (x0, y0) == (x1, y1):
            ax.add_patch(plt.Circle((x0 / R, (B.BOARD_H - y0) / R), d / 2 / R, color='#111'))
        else:
            ax.plot([x0 / R, x1 / R], [(B.BOARD_H - y0) / R, (B.BOARD_H - y1) / R], color='#111', lw=d / R * 0.72, solid_capstyle='round')
    fig.savefig(out, dpi=200)
    print('wrote', out)
