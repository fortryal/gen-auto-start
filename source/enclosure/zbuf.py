import sys, numpy as np
from PIL import Image, ImageDraw, ImageFont
import enclosure as E
from mesh import Mesh, rect, circle, rrect
import board as B

def look(eye, target, up=(0, 0, 1)):
    f = np.array(target, float) - eye; f /= np.linalg.norm(f)
    r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
    return np.array([r, u, -f])

def render(objs, eye, target, W=1400, Hh=1000, fov=0.9, bg=(245, 245, 245)):
    eye = np.array(eye, float); Rm = look(eye, target)
    zb = np.full((Hh, W), np.inf); img = np.zeros((Hh, W, 3)); img[:] = np.array(bg) / 255
    light = np.array([0.35, -0.45, 0.82]); light /= np.linalg.norm(light)
    f = W / 2 / np.tan(fov / 2)
    for tris, color in objs:
        T = np.array(tris, float)
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
        shade = 0.35 + 0.65 * np.abs(n @ light)
        C = (T - eye) @ Rm.T            # camera coords, -z forward
        z = -C[:, :, 2]
        sx = W / 2 + f * C[:, :, 0] / z; sy = Hh / 2 - f * C[:, :, 1] / z
        for k in range(len(T)):
            if (z[k] <= 0.1).any(): continue
            xs, ys, zs = sx[k], sy[k], z[k]
            x0, x1 = int(max(np.floor(xs.min()), 0)), int(min(np.ceil(xs.max()), W - 1))
            y0, y1 = int(max(np.floor(ys.min()), 0)), int(min(np.ceil(ys.max()), Hh - 1))
            if x1 < x0 or y1 < y0: continue
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(den) < 1e-9: continue
            px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            a = ((ys[1] - ys[2]) * (px - xs[2]) + (xs[2] - xs[1]) * (py - ys[2])) / den
            b = ((ys[2] - ys[0]) * (px - xs[2]) + (xs[0] - xs[2]) * (py - ys[2])) / den
            c = 1 - a - b
            m = (a >= -1e-4) & (b >= -1e-4) & (c >= -1e-4)
            if not m.any(): continue
            iz = a / zs[0] + b / zs[1] + c / zs[2]; depth = 1 / iz
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            m &= depth < sub
            sub[m] = depth[m]
            img[y0:y1 + 1, x0:x1 + 1][m] = np.array(color) * shade[k]
    # edge outline from depth discontinuities
    d = np.where(np.isinf(zb), 1e5, zb)
    gx = np.abs(np.diff(d, axis=1, prepend=d[:, :1])); gy = np.abs(np.diff(d, axis=0, prepend=d[:1]))
    edge = (gx + gy) > 3
    img[edge] *= 0.35
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))

def boxmesh(m, x0, y0, z0, x1, y1, z1):
    m.prism(rect(x0, y0, x1, y1), [], z0, z1)

def scene(lift=55, show_lid=True):
    objs = []
    objs.append((E.tray().tris, (0.62, 0.66, 0.70)))
    x0, y0 = E.PCB_X0, E.PCB_Y0; zb = E.FLOOR + E.STANDOFF_H
    pcb = Mesh(); boxmesh(pcb, x0, y0, zb, x0 + B.BOARD_W, y0 + B.BOARD_H, zb + 1.6)
    objs.append((pcb.tris, (0.12, 0.45, 0.2)))
    cy = B.courtyards()
    col = {'ESP32S3': (0.1, 0.1, 0.12), 'DIP6': (0.9, 0.9, 0.9), 'PICO': (0.15, 0.55, 0.25), 'ELEC10': (0.15, 0.2, 0.5), 'SIP3': (0.2, 0.2, 0.2), 'TERM2': (0.1, 0.45, 0.2),
           'BUZ12': (0.1, 0.1, 0.1), 'DIP16': (0.15, 0.15, 0.15), 'DIP4': (0.9, 0.9, 0.9)}
    Hh = {'ESP32S3': 14, 'DIP6': 4.5, 'PICO': 13, 'ELEC10': 17, 'SIP3': 11, 'TERM2': 10, 'BUZ12': 9.5, 'DIP16': 5, 'DIP4': 4.5, 'LED3': 5}
    parts = {}
    for ref, c in B.C.items():
        a, b, cc, d = cy[ref]
        h = Hh.get(c['fp'], 2.5)
        k = col.get(c['fp'], (0.75, 0.6, 0.45) if c['fp'].startswith(('R', 'D', 'C', 'P')) else (0.25, 0.25, 0.25))
        if c['fp'] == 'TERM2':
            k = (0.1, 0.5, 0.25)
        m = parts.setdefault(k, Mesh())
        if c['fp'] in ('ELEC10', 'BUZ12'):
            r = (cc - a) / 2 - 0.3
            m.prism(circle(x0 + (a + cc) / 2, y0 + (b + d) / 2, r, 32), [], zb + 1.6, zb + 1.6 + h)
        else:
            boxmesh(m, x0 + a + 0.4, y0 + b + 0.4, zb + 1.6, x0 + cc - 0.4, y0 + d - 0.4, zb + 1.6 + h)
    for k, m in parts.items():
        objs.append((m.tris, k))
    g, W, H, zc = E.gland_plate()
    g.transform(lambda v: (E.PLATE_X0 + v[0], v[2] + 0.05, E.FLOOR + 0.2 + v[1]))
    objs.append((g.tris, (0.95, 0.6, 0.2)))
    # glands
    gl = Mesh()
    for u in E.GLAND_U.values():
        gl.prism(circle(E.PLATE_X0 + u, 0, 7.5, 6), [], 0, 1)
    gl.transform(lambda v: (v[0], -v[2] * 14 + 0.0, E.FLOOR + 0.2 + zc + v[1]))
    objs.append((gl.tris, (0.15, 0.15, 0.15)))
    ant = Mesh(); ant.prism(circle(E.PLATE_X0 + E.ANT_U, 0, 4.5, 16), [], 0, 1); ant.prism(circle(E.PLATE_X0 + E.ANT_U, 0, 3.0, 16), [], 1, 9)
    ant.transform(lambda v: (v[0], -v[2] * 6, E.FLOOR + 0.2 + zc + v[1]))
    objs.append((ant.tris, (0.2, 0.2, 0.22)))
    if show_lid:
        lid = E.lid(); lid.transform(lambda v: (v[0], v[1], v[2] + lift))
        objs.append((lid.tris, (0.25, 0.42, 0.72)))
        mods = Mesh()
        cx, cyy = E.OLED_C
        boxmesh(mods, cx - 17.5, cyy - 16.5, E.ZTOP - 5 + lift, cx + 17.5, cyy + 16.5, E.ZTOP - 0.2 + lift)
        ex, ey = E.ENC_C; boxmesh(mods, ex - 13, ey - 9.5, E.ZTOP - 16 + lift, ex + 13, ey + 9.5, E.ZTOP - 8 + lift)
        bx, by = E.BTN_C; mods.prism(circle(bx, by, 7, 24), [], E.ZTOP - 18 + lift, E.ZTOP + lift)
        f0, f1, f2, f3 = E.FOB_BAY; boxmesh(mods, f0 + 3, f1 + 8, E.ZTOP - 13 + lift, f2 - 3, f3 - 4, E.ZTOP + lift)
        objs.append((mods.tris, (0.85, 0.85, 0.88)))
        kn = Mesh(); kn.prism(circle(ex, ey, 7, 24), [], E.ZTOP + 3 + lift, E.ZTOP + 18 + lift)
        kn.prism(circle(bx, by, 6, 24), [], E.ZTOP + 3 + lift, E.ZTOP + 6 + lift)
        objs.append((kn.tris, (0.15, 0.15, 0.18)))
    return objs

if __name__ == '__main__':
    im = render(scene(60), eye=(-140, -220, 260), target=(80, 62, 40))
    im.save('/tmp/assembly.png')
    im2 = render(scene(0, show_lid=False), eye=(80, 62, 380), target=(80, 62.01, 0), fov=0.6, W=1100, Hh=1000)
    im2.save('/tmp/tray_top.png')
    im3 = render(scene(0, show_lid=True), eye=(-90, -230, 170), target=(80, 62, 30), fov=0.7)
    im3.save('/tmp/closed.png')
