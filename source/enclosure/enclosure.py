"""Gen Auto-Start enclosure Rev A: tray + lid + slide-in gland plate. All dims mm.
Tray internal frame: x 0..IW, y 0..IH (y=0 = cable-entry wall, at the bottom when wall-mounted), z up from the bed.
The board sits on 4 standoffs. Everything on the front is mounted to the lid (faceplate): OLED (4x M3x6 into lid bosses, pins down),
panel encoder and push button (nuts), and three 5 mm LEDs (panel holders). Each plugs into the board with a JST XH lead.
The radio module is on the board; its IPEX pigtail goes to the SMA hole in the gland plate. USB-C is a window in the left wall.
"""
import math, sys, json, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pcb'))
import board as B
from mesh import Mesh, rect, rrect, circle

T = 2.2            # wall
FLOOR = 2.2
PCB_X0, PCB_Y0 = 1.5, 18.5     # 18.5: ~10 mm more room between the glands and the terminals to route the field cables
IW = round(B.BOARD_W + 2 * PCB_X0, 2)          # 89.4
IH = round(PCB_Y0 + B.BOARD_H + 6.5, 2)        # 89.2 (6.5 mm for the module antenna overhang)
STANDOFF_H = 4.0
ZB = FLOOR + STANDOFF_H                          # board underside
ZTOP = ZB + 1.6 + 22.0   # top of walls = lid underside: 22 mm above the board for the lid parts and XH plugs
LID_T = 2.5
BOSS = [(-2.4, -2.4), (IW + 2.4, -2.4), (-2.4, IH + 2.4), (IW + 2.4, IH + 2.4)]   # external corner bosses
BOSS_R, BOSS_PILOT = 4.4, 2.6   # corner bosses: M3 self-tapping screws straight into the plastic (no inserts)
OPEN_X0, OPEN_X1, OPEN_Z0 = 4.0, IW - 4.0, 3.4     # cable-entry opening in the y=0 wall
PLATE_X0, PLATE_X1, PLATE_T = 1.0, IW - 1.0, 2.4
SLOT = 2.7
GLAND_U = {'AC SENSE': 14.5 - PLATE_X0, 'BATT': 37.0 - PLATE_X0, 'DRY': 73.0 - PLATE_X0}   # AC gland clear of the rib and corner post; BATT 4 mm right of J1 for spanner room
ANT_U = 55.0 - PLATE_X0          # 433 MHz antenna SMA bulkhead on the gland plate, midway between BATT and DRY
GLAND_V = 11.0      # gland centre height above the floor
EAR_W, EAR_L = 18.0, 11.0


def bxy(x, y):
    """board coords -> tray coords"""
    return PCB_X0 + x, PCB_Y0 + y


# front-panel features (tray frame); all positions chosen over low parts on the board (see the clearance check)
_o = B.C
OLED_SIZE = (35.4, 33.5)                                       # 1.3" SH1106 module PCB
OLED_DX = 6.0                                                  # OLED module 6 mm toward the middle
OLED_MOD = (bxy(1.0 + OLED_DX, 30.0), bxy(1.0 + OLED_DX + OLED_SIZE[0], 30.0 + OLED_SIZE[1]))
OLED_T = 2.7                                                   # module thickness (glass + PCB)
OLED_C = bxy(1.0 + OLED_DX + OLED_SIZE[0] / 2, 30.0 + OLED_SIZE[1] / 2 - 1.0); OLED_WIN = (31.0, 17.0)
WIN_STEP = (1.0, 1.3)                                          # window: lower 1.0 mm at size, upper part 1.3 mm larger each side
PANEL_ROW_Y, PANEL_PITCH = PCB_Y0 + 18.5, 24.0                         # knob and BACK button side by side, centred under the display
ENC_C, ENC_D = (OLED_C[0] - PANEL_PITCH / 2, PANEL_ROW_Y), 7.2  # EC11 with M7 bushing, nut on top
ENC_BODY = (12.5, 13.5, 14.0)                                  # body w, h, depth below the lid incl. pins + soldered leads
BTN_C, BTN_D = (OLED_C[0] + PANEL_PITCH / 2, PANEL_ROW_Y), 12.2  # 12 mm panel push button, nut underneath
BTN_BODY = (14.0, 18.0)                                        # nut/body diameter, depth below the lid incl. lugs
LEDS = [bxy(x, 58.0) for x in (64.0, 72.0, 80.0)]              # PWR, RUN, FAULT (5 mm LEDs in panel holders)
LED_HOLE, LED_DEPTH = 6.2, 14.0
USB_Y = bxy(0, _o['J5']['y'])[1]                               # USB-C window in the left (x = 0) wall
USB_Z = ZB + 1.6 + 1.6
USB_W, USB_H = 13.0, 8.0
# USB-C slide door: a 1.6 mm shutter in two L-rails on the outside of the left wall. It slides along z (away from the
# mounting wall): pushed down onto the bottom stop it covers the window, pushed up it clears it. A small bump on its
# inner face clicks into the window when closed; friction holds it open. Insert it from the top before fitting the lid; the lid
# covers the rail tops, so the door is captive.
DOOR = dict(t=1.6, gap=0.2, over=1.5, side=0.3, stem=2.0, lip_t=1.25, margin=2.0, bump=0.55)
# OLED module: screwed through its 4 corner M3 holes into 4 lid bosses with M3x6 self-tapping screws (no clamp bars,
# nothing presses on the parts on the back of the module). The bosses hold the module PCB's front face OLED_BOSS['h']
# below the lid, which leaves the glass ~1.4 mm behind the window and gives an M3x6 screw ~4.8 mm of blind pilot.
OLED_HOLE_IN = 2.5                                             # hole centres inset from the module edges (measure yours)
OLED_PCB_T, OLED_GLASS_T = 1.2, 1.5
OLED_BOSS = dict(h=2.9, r=2.4, pilot=2.6, skin=0.5)
BEZEL = dict(w=1.0, gap=0.15, slope=0.75)                      # window bezel down to the glass + its chamfer (see lid())


def oled_holes():
    """centres of the module's 4 corner mounting holes (tray frame)"""
    (x0, y0), (x1, y1) = OLED_MOD
    i = OLED_HOLE_IN
    return [(x0 + i, y0 + i), (x1 - i, y0 + i), (x0 + i, y1 - i), (x1 - i, y1 - i)]


def boss_corners(poly):
    """Replace each outer corner (ox0/ox1, oy0/oy1) of a polygon by the outside arc of its corner boss, so the boss is
    part of the same solid and its screw hole can be cut cleanly (no wall or floor left inside the hole)."""
    from mesh import ccw as _ccw
    poly = _ccw(list(poly))
    corners = {(-T, -T): BOSS[0], (IW + T, -T): BOSS[1], (-T, IH + T): BOSS[2], (IW + T, IH + T): BOSS[3]}
    out, n = [], len(poly)
    for i, v in enumerate(poly):
        key = (round(v[0], 6), round(v[1], 6))
        c = next((b for k, b in corners.items() if abs(k[0] - key[0]) < 1e-6 and abs(k[1] - key[1]) < 1e-6), None)
        if c is None:
            out.append(v); continue
        p, q = poly[i - 1], poly[(i + 1) % n]

        def hit(a, b, entering):
            dx, dy = b[0] - a[0], b[1] - a[1]
            fx, fy = a[0] - c[0], a[1] - c[1]
            A, Bq, C = dx * dx + dy * dy, 2 * (fx * dx + fy * dy), fx * fx + fy * fy - BOSS_R ** 2
            r = math.sqrt(Bq * Bq - 4 * A * C)
            t = (-Bq - r) / (2 * A) if entering else (-Bq + r) / (2 * A)
            return a[0] + t * dx, a[1] + t * dy
        e, x = hit(p, v, True), hit(v, q, False)
        a0 = math.atan2(e[1] - c[1], e[0] - c[0]); a1 = math.atan2(x[1] - c[1], x[0] - c[0])
        while a1 <= a0:
            a1 += 2 * math.pi
        k = max(8, int((a1 - a0) / (2 * math.pi) * 48))
        out += [(c[0] + BOSS_R * math.cos(a0 + (a1 - a0) * j / k), c[1] + BOSS_R * math.sin(a0 + (a1 - a0) * j / k)) for j in range(k + 1)]
    return out


def boss_holes(d):
    return [circle(x, y, d / 2, 24) for (x, y) in BOSS]


def usb_door_geom():
    d = DOOR
    uy0, uy1 = USB_Y - USB_W / 2, USB_Y + USB_W / 2
    uz0, uz1 = USB_Z - USB_H / 2, USB_Z + USB_H / 2
    dy0, dy1 = uy0 - d['over'], uy1 + d['over']                     # door width
    dx1 = -T - d['gap']; dx0 = dx1 - d['t']                         # door thickness (x)
    dz0, dz1 = uz0 - d['margin'], uz1 + d['margin']                 # door closed position (z)
    sx1 = -T + 0.05; sx0 = dx0 - d['gap']                           # rail stems from the wall out to the lip
    lx0 = sx0 - d['lip_t']                                          # lips
    ly0, ly1 = dy0 - d['side'] - d['stem'], dy1 + d['side'] + d['stem']
    return dict(uy0=uy0, uy1=uy1, uz0=uz0, uz1=uz1, dy0=dy0, dy1=dy1, dx0=dx0, dx1=dx1, dz0=dz0, dz1=dz1,
                sx0=sx0, sx1=sx1, lx0=lx0, ly0=ly0, ly1=ly1)


def usb_door():
    """the shutter, printed standing up in its installed orientation (no supports)"""
    g, d = usb_door_geom(), DOOR
    m = Mesh()
    L = g['dz1'] - g['dz0']
    m.prism(rect(g['dx0'], g['dy0'], g['dx1'], g['dy1']), [], 0, L)
    # detent bump: when the door sits on its stop, the bump's top face is 0.1 mm under the top edge of the USB opening,
    # so the door can't creep open; pushing it up makes the bump climb over that edge
    zt = (g['uz1'] - g['dz0']) - 0.1
    yc = (g['dy0'] + g['dy1']) / 2
    m.prism(rect(g['dx1'] - 0.01, yc - 2.0, g['dx1'] + d['bump'], yc + 2.0), [], zt - 1.0, zt)
    m.prism(rect(g['dx1'] - 0.01, yc - 2.0, g['dx1'] + d['bump'] * 0.5, yc + 2.0), [], zt - 1.8, zt - 0.99)   # lead-in step
    for k in range(3):                                               # grip ridges between the rail lips
        z = L - 1.6 - 2.2 * k
        m.prism(rect(g['dx0'] - 0.8, g['uy0'] + 1.5, g['dx0'] + 0.01, g['uy1'] - 1.5), [], z - 0.4, z + 0.4)
    m.transform(lambda v: (v[0] - g['dx0'] + 0.8, v[1] - g['dy0'], v[2]))
    return m


def tray():
    m = Mesh()
    ox0, oy0, ox1, oy1 = -T, -T, IW + T, IH + T
    # floor in two layers: the PCB-standoff pilot holes run 1.4 mm down into the floor so an M3x6 screw never bottoms out
    sole = 0.8
    # corner bosses carry the lid screws (M3 self-tapping, 2.6 mm pilot). They are part of the floor, sill and wall
    # outlines; the pilot holes are blind, starting above the floor
    outer = boss_corners(rect(ox0, oy0, ox1, oy1))
    m.prism(outer, [], 0, sole)
    m.prism(outer, [circle(*bxy(hx, hy), 1.3, 16) for (hx, hy) in B.MOUNT_HOLES], sole - 0.01, FLOOR)
    for y_edge, s in ((oy0, -1), (oy1, 1)):               # wall-mount ears, top and bottom centre
        e = rrect(IW / 2 - EAR_W / 2, min(y_edge, y_edge + s * EAR_L) - (2 if s > 0 else 0),
                  IW / 2 + EAR_W / 2, max(y_edge, y_edge + s * EAR_L) + (2 if s < 0 else 0), 3)
        m.prism(e, [circle(IW / 2, y_edge + s * EAR_L / 2, 2.4, 24)], 0, FLOOR)
    m.prism(outer, [rect(0, 0, IW, IH)] + boss_holes(BOSS_PILOT), FLOOR - 0.01, OPEN_Z0)     # sill
    # walls above the sill: opening in the y=0 wall (gland plate) and a 13 x 8 mm window in the left wall for USB-C
    uy0, uy1 = USB_Y - USB_W / 2, USB_Y + USB_W / 2
    uz0, uz1 = USB_Z - USB_H / 2, USB_Z + USB_H / 2
    ring = [(ox0, oy0), (OPEN_X0, oy0), (OPEN_X0, 0), (0, 0), (0, IH), (IW, IH), (IW, 0), (OPEN_X1, 0),
            (OPEN_X1, oy0), (ox1, oy0), (ox1, oy1), (ox0, oy1)]
    H = boss_holes(BOSS_PILOT)
    m.prism(boss_corners(ring), H, OPEN_Z0 - 0.01, uz0)
    m.prism(boss_corners([(ox0, oy0), (OPEN_X0, oy0), (OPEN_X0, 0), (0, 0), (0, uy0), (ox0, uy0)]), [H[0]], uz0 - 0.01, uz1)
    m.prism(boss_corners([(ox0, uy1), (0, uy1), (0, IH), (IW, IH), (IW, 0), (OPEN_X1, 0), (OPEN_X1, oy0), (ox1, oy0), (ox1, oy1), (ox0, oy1)]),
            H[1:], uz0 - 0.01, uz1)
    m.prism(boss_corners(ring), H, uz1 - 0.01, ZTOP)
    for (hx, hy) in B.MOUNT_HOLES:                        # PCB standoffs (M3 self-tapping, 2.6 mm pilot)
        x, y = bxy(hx, hy)
        m.prism(circle(x, y, 3.2, 24), [circle(x, y, 1.3, 16)], FLOOR - 0.01, ZB)
    # gland-plate retaining ribs, full height, tied into the side walls
    for (x0, x1) in ((-0.2, PLATE_X0 + 2.6), (PLATE_X1 - 2.6, IW + 0.2)):
        m.prism(rect(x0, SLOT, x1, SLOT + 2.2), [], FLOOR - 0.01, ZTOP)
    # USB-C slide-door rails on the outside of the left wall, with a bottom stop that sets the closed position
    g = usb_door_geom()
    m.prism(rect(g['lx0'], g['ly0'], g['sx1'], g['ly1']), [], 0, g['dz0'])                       # stop block
    for (a, b, la, lb) in ((g['ly0'], g['dy0'] - DOOR['side'], g['ly0'], g['dy0'] + DOOR['over']),
                           (g['dy1'] + DOOR['side'], g['ly1'], g['dy1'] - DOOR['over'], g['ly1'])):
        m.prism(rect(g['sx0'] - 0.01, a, g['sx1'], b), [], g['dz0'] - 0.01, ZTOP)              # stem
        m.prism(rect(g['lx0'], la, g['sx0'], lb), [], g['dz0'] - 0.01, ZTOP)                   # lip over the door edge
    return m


def lid():
    m = Mesh()
    ox0, oy0, ox1, oy1 = -T, -T, IW + T, IH + T
    outline = boss_corners(rect(ox0, oy0, ox1, oy1))
    LH = boss_holes(3.4)                                  # M3 clearance through the lid
    cx, cy = OLED_C
    common = [circle(*ENC_C, ENC_D / 2, 32), circle(*BTN_C, BTN_D / 2, 40)] + [circle(x, y, LED_HOLE / 2, 28) for (x, y) in LEDS]
    w2, h2, e = OLED_WIN[0] / 2, OLED_WIN[1] / 2, WIN_STEP[1]
    OP = [circle(x, y, OLED_BOSS['pilot'] / 2, 16) for (x, y) in oled_holes()]
    zs = ZTOP + LID_T - OLED_BOSS['skin']
    # window: one continuous chamfer from the bottom of the bezel (just above the glass) out to the front face.
    # It grows BEZEL['slope'] mm per mm of height (0.75 = 53 deg from the face): a true 45 deg would leave only
    # 0.2 mm of plastic beside the two lower screw pilots. Steeper than 45 deg also prints without supports.
    zb = ZTOP - (OLED_BOSS['h'] - OLED_GLASS_T) + BEZEL['gap']
    g_ = BEZEL['slope']
    def win(z, extra=0.0):
        d = g_ * (z - zb) + extra
        return rrect(cx - w2 - d, cy - h2 - d, cx + w2 + d, cy + h2 + d, 1.0 + d)
    n = 24
    for k in range(n):
        z0 = ZTOP + LID_T * k / n; z1 = ZTOP + LID_T * (k + 1) / n
        m.prism(outline, LH + common + (OP if z1 <= zs + 1e-6 else []) + [win((z0 + z1) / 2)], z0 - (0.01 if k else 0), z1)
    g = usb_door_geom()                                   # cap over the USB-door rails: keeps the door captive
    m.prism(rrect(g['lx0'], g['ly0'], -T + 0.5, g['ly1'], 0.8), [], ZTOP, ZTOP + LID_T)
    # locating lip just inside the walls (3 sides; the cable-entry side is held by the plate)
    c, w, h = 0.35, 1.6, 2.5
    z0 = ZTOP - h
    m.prism(rect(4, IH - c - w, IW - 4, IH - c), [], z0, ZTOP + 0.01)
    m.prism(rect(c, 6, c + w, IH - 4), [], z0, ZTOP + 0.01)
    m.prism(rect(IW - c - w, 6, IW - c, IH - 4), [], z0, ZTOP + 0.01)
    # OLED: locating frame (ribs as deep as the module sits, gap at the pin edge for the lead) + 4 screw bosses
    (x0, y0), (x1, y1) = OLED_MOD
    x0 -= 0.3; y0 -= 0.3; x1 += 0.3; y1 += 0.3
    gx0, gx1 = (x0 + x1) / 2 - 8, (x0 + x1) / 2 + 8
    # module is fitted pins-down (header toward the bottom edge, y0), so the lead gap is in the bottom rib
    m.prism([(x0 - 1.2, y1 + 1.2), (x0 - 1.2, y0 - 1.2), (gx0, y0 - 1.2), (gx0, y0), (x0, y0), (x0, y1),
             (x1, y1), (x1, y0), (gx1, y0), (gx1, y0 - 1.2), (x1 + 1.2, y0 - 1.2), (x1 + 1.2, y1 + 1.2)], [],
            ZTOP - OLED_BOSS['h'] - OLED_PCB_T, ZTOP + 0.01)
    for (px, py) in oled_holes():
        m.prism(circle(px, py, OLED_BOSS['r'], 24), [circle(px, py, OLED_BOSS['pilot'] / 2, 16)], ZTOP - OLED_BOSS['h'], ZTOP + 0.01)
    # bezel: a 1.0 mm (0.04") wall round the window, hanging down from the lid to just above the glass, so the window
    # reads as one continuous frame down to the display (no visible air gap or glass edge). It stops BEZEL_GAP above
    # the glass so the screws never press the glass against it.
    # the bezel wall is BEZEL['w'] thick and leans with the chamfer, so its inside face continues the window's slope
    nb = 8
    for k in range(nb):
        z0 = zb + (ZTOP - zb) * k / nb; z1 = zb + (ZTOP - zb) * (k + 1) / nb
        zm = (z0 + z1) / 2
        m.prism(win(zm, BEZEL['w']), [win(zm)], z0, z1 + 0.01)
    return m


def gland_plate():
    """flat plate in its own frame: u along tray x (0..W), v up from the floor (0..H), thickness along z for printing."""
    W = PLATE_X1 - PLATE_X0
    H = ZTOP - FLOOR - 0.4
    holes = [circle(u, GLAND_V, 6.35, 40) for u in GLAND_U.values()]
    holes.append(circle(ANT_U, GLAND_V, 3.3, 28))          # SMA bulkhead for the 433 MHz antenna
    m = Mesh()
    m.prism(rrect(0, 0, W, H, 1.5), holes, 0, PLATE_T)
    return m, W, H, GLAND_V


if __name__ == '__main__':
    t = tray(); p, v = t.check(); print('tray   problems', p, 'volume cm3 %.1f' % (v / 1000), 'tris', len(t.tris)); t.save('GenAutoStart_RevA_tray.stl', 'tray')
    l = lid(); p, v = l.check(); print('lid    problems', p, 'volume cm3 %.1f' % (v / 1000))
    l.transform(lambda vtx: (vtx[0], IH - vtx[1], ZTOP + LID_T - vtx[2]))
    p, v = l.check(); print('lid(print) problems', p); l.save('GenAutoStart_RevA_lid.stl', 'lid')
    g, W, H, zc = gland_plate(); p, v = g.check(); print('plate  problems', p, 'W x H', round(W, 1), round(H, 1)); g.save('GenAutoStart_RevA_gland_plate.stl', 'gland_plate')
    u = usb_door(); p, v = u.check(); print('door   problems', p, usb_door_geom()); u.save('GenAutoStart_RevA_usb_door.stl', 'usb_door')
    ext = (IW + 2 * T, IH + 2 * T, ZTOP + LID_T)
    print('outside (without ears/bosses): %.1f x %.1f x %.1f mm' % ext)
    json.dump(dict(IW=IW, IH=IH, T=T, ZTOP=ZTOP, PCB_X0=PCB_X0, PCB_Y0=PCB_Y0, outside=ext), open('dims.json', 'w'))
