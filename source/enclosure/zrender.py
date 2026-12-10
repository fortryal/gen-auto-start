import sys, os, numpy as np
from PIL import Image
import enclosure as E
from mesh import Mesh, rect, circle, rrect
import board as B
sys.path.insert(0, '/home/claude/gas/enclosure2')
from zrender import render   # z-buffer renderer


def boxmesh(m, x0, y0, z0, x1, y1, z1):
    m.prism(rect(x0, y0, x1, y1), [], z0, z1)


HGT = {'TERM2': 10.0, 'SIP3': 10.5, 'BUZ12': 9.5, 'HDR2': 0.3, 'XH2': 7.0, 'XH4': 7.0, 'XH5': 7.0, 'XH8': 7.0,
       'WROOM1': 3.1, 'USBC': 3.2, 'SMDIP4': 3.5, 'SMA': 2.3, 'SOT223': 1.7, 'R2512': 0.7,
       'E07': 3.0, 'IND6045': 4.5, 'TANT6032': 2.8, 'TACT5': 1.8, 'SOIC8EP': 1.6, 'TP': 0.05}
COL = {'TERM2': (0.1, 0.5, 0.25), 'SIP3': (0.15, 0.15, 0.15), 'BUZ12': (0.08, 0.08, 0.08), 'WROOM1': (0.78, 0.78, 0.8),
       'USBC': (0.8, 0.8, 0.82), 'SMDIP4': (0.95, 0.95, 0.95), 'XH2': (0.93, 0.92, 0.86), 'XH4': (0.93, 0.92, 0.86),
       'XH5': (0.93, 0.92, 0.86), 'XH8': (0.93, 0.92, 0.86), 'E07': (0.8, 0.8, 0.82), 'IND6045': (0.2, 0.2, 0.22),
       'TANT6032': (0.85, 0.65, 0.15), 'TACT5': (0.7, 0.7, 0.72)}


def lid_assembly(lift=0.0, knobs=True):
    """lid and everything mounted to it, in closed coordinates raised by lift"""
    Z = E.ZTOP + lift; ZL = Z + E.LID_T
    objs = []
    lid = E.lid(); lid.transform(lambda v: (v[0], v[1], v[2] + lift))
    objs.append((lid.tris, (0.25, 0.42, 0.72)))
    (ox0, oy0), (ox1, oy1) = E.OLED_MOD
    cx, cyy = E.OLED_C
    zf = Z - E.OLED_BOSS['h']                                   # module PCB front face
    m = Mesh(); boxmesh(m, ox0, oy0, zf - E.OLED_PCB_T, ox1, oy1, zf); objs.append((m.tris, (0.15, 0.3, 0.6)))
    m = Mesh(); boxmesh(m, ox0 + 0.5, cyy - 11.5, zf, ox1 - 0.5, cyy + 11.5, zf + E.OLED_GLASS_T); objs.append((m.tris, (0.05, 0.05, 0.06)))
    m = Mesh()
    for (px, py) in E.oled_holes():                             # M3x6 pan heads on the back of the module
        m.prism(circle(px, py, 2.75, 16), [], zf - E.OLED_PCB_T - 2.0, zf - E.OLED_PCB_T)
    objs.append((m.tris, (0.6, 0.6, 0.62)))
    ex, ey = E.ENC_C; w, h, dp = E.ENC_BODY
    m = Mesh(); boxmesh(m, ex - w / 2, ey - h / 2, Z - 6.5, ex + w / 2, ey + h / 2, Z); objs.append((m.tris, (0.55, 0.55, 0.58)))
    m = Mesh(); m.prism(circle(ex, ey, 3.5, 24), [], Z - 0.1, ZL + 2.0); m.prism(circle(ex, ey, 5.0, 6), [], ZL, ZL + 2.0)
    objs.append((m.tris, (0.72, 0.72, 0.75)))
    bx, by = E.BTN_C
    m = Mesh(); m.prism(circle(bx, by, 6.0, 28), [], Z - 14, Z); m.prism(circle(bx, by, 7.5, 6), [], Z - 2.5, Z)
    objs.append((m.tris, (0.2, 0.2, 0.22)))
    m = Mesh()
    for (x, y) in E.LEDS:
        m.prism(circle(x, y, 3.0, 20), [], Z - 4, ZL + 0.6); m.prism(circle(x, y, 3.8, 20), [], ZL, ZL + 0.6)
    objs.append((m.tris, (0.12, 0.12, 0.12)))
    if knobs:
        m = Mesh(); m.prism(circle(ex, ey, 7.5, 32), [], ZL + 2.2, ZL + 16); objs.append((m.tris, (0.12, 0.12, 0.14)))
        m = Mesh(); m.prism(circle(bx, by, 5.4, 28), [], ZL, ZL + 3.0); m.prism(circle(bx, by, 7.2, 6), [], ZL, ZL + 1.8)
        objs.append((m.tris, (0.75, 0.15, 0.12)))
    return objs


def scene(lift=40, show_lid=True):
    objs = [(E.tray().tris, (0.62, 0.66, 0.70))]
    zb = E.ZB
    pcb = Mesh(); boxmesh(pcb, E.PCB_X0, E.PCB_Y0, zb, E.PCB_X0 + B.BOARD_W, E.PCB_Y0 + B.BOARD_H, zb + 1.6)
    objs.append((pcb.tris, (0.12, 0.45, 0.2)))
    cy = B.courtyards()
    parts = {}
    zt = zb + 1.6
    for ref, c in B.C.items():
        if c['asm'] == 'none':
            continue
        a, b, cc, d = cy[ref]
        x0, y0 = E.bxy(a, b); x1, y1 = E.bxy(cc, d)
        h = HGT.get(c['fp'], 1.0)
        k = COL.get(c['fp'], (0.35, 0.3, 0.25))
        m = parts.setdefault(k, Mesh())
        if c['fp'] == 'BUZ12':
            m.prism(circle((x0 + x1) / 2, (y0 + y1) / 2, 6.0, 32), [], zt, zt + h)
        elif c['fp'] == 'WROOM1':
            boxmesh(m, x0 + 0.6, y0 + 0.6, zt, x1 - 0.6, E.PCB_Y0 + B.BOARD_H + 5.6, zt + h)
        elif c['fp'] == 'E07':        # 14 x 20 mm module (courtyard is larger)
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            boxmesh(m, mx - 10, my - 7, zt, mx + 10, my + 7, zt + h)
        else:
            boxmesh(m, x0 + 0.3, y0 + 0.3, zt, x1 - 0.3, y1 - 0.3, zt + h)
    for k, m in parts.items():
        objs.append((m.tris, k))
    g, W, H, zc = E.gland_plate()
    g.transform(lambda v: (E.PLATE_X0 + v[0], v[2] + 0.05, E.FLOOR + 0.2 + v[1]))
    objs.append((g.tris, (0.95, 0.6, 0.2)))
    gl = Mesh()
    for u in E.GLAND_U.values():
        gl.prism(circle(E.PLATE_X0 + u, 0, 7.5, 6), [], 0, 1)
    gl.transform(lambda v: (v[0], -v[2] * 14, E.FLOOR + 0.2 + zc + v[1]))
    objs.append((gl.tris, (0.15, 0.15, 0.15)))
    ant = Mesh(); ant.prism(circle(E.PLATE_X0 + E.ANT_U, 0, 4.0, 16), [], 0, 1)
    ant.transform(lambda v: (v[0], -v[2] * 8, E.FLOOR + 0.2 + zc + v[1]))
    objs.append((ant.tris, (0.75, 0.62, 0.2)))
    if show_lid:
        objs += lid_assembly(lift, knobs=True)
    return objs


if __name__ == '__main__':
    cx, cy = E.IW / 2, E.IH / 2
    render(scene(45), eye=(-75, -150, 150), target=(cx, cy, 15)).save('/tmp/enclosure_assembly.png')
    render(scene(0, show_lid=False), eye=(cx, cy, 240), target=(cx, cy + 0.01, 0), fov=0.6, W=1100, Hh=1000).save('/tmp/enclosure_tray_top.png')
    render(scene(0, show_lid=True), eye=(-55, -130, 110), target=(cx, cy, 12), fov=0.75).save('/tmp/enclosure_closed.png')
    print('ok')
