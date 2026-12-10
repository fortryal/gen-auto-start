"""Overlay every part's reference (not already printed on the silkscreen) onto the top render.
Labels are drawn in cyan so they read as annotations, not silkscreen. Usage: python3 label_render.py in.png out.png"""
import sys, numpy as np
from PIL import Image, ImageDraw, ImageFont
import board as B

SRC, OUT = sys.argv[1], sys.argv[2]
im = Image.open(SRC).convert('RGB')
W, H = im.size
S = W / B.BOARD_W                                   # px per mm
FONT = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', int(1.15 * S))
CYAN, DARK = (90, 225, 255), (0, 0, 0)

ON_SILK = {'R20', 'R21', 'R22', 'R23', 'U5', 'J1', 'J14', 'J2', 'D1', 'D2', 'D3', 'D5', 'D7', 'L1', 'Q1', 'Q2',
           'Q3', 'R1', 'U2B', 'U3', 'U4', 'BZ1', 'J8', 'J9', 'J12', 'J13'}
# where the printed name differs from the reference, say both
ALIAS = {'SW1': 'SW1', 'SW2': 'SW2', 'U7': 'U7', 'J5': 'J5', 'TP1': 'TP1', 'TP2': 'TP2', 'TP3': 'TP3'}

a = np.asarray(im).astype(int)
gold = (a[..., 0] > 150) & (a[..., 1] > 120) & (a[..., 2] < 140)
white = (a[..., 0] > 200) & (a[..., 1] > 200) & (a[..., 2] > 200)
dark = a.sum(-1) < 90
occ = gold | white | dark
pad = int(0.25 * S)
occ[:pad, :] = occ[-pad:, :] = True; occ[:, :pad] = occ[:, -pad:] = True
ii = np.cumsum(np.cumsum(np.pad(occ, ((1, 0), (1, 0))).astype(np.int32), 0), 1)


def cost(x0, y0, x1, y1):
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
        return 1e9
    return ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]


def px(x, y):
    return x * S, (B.BOARD_H - y) * S


court = B.courtyards()
d = ImageDraw.Draw(im)
todo = [r for r in B.C if r not in ON_SILK]
todo.sort(key=lambda r: (court[r][2] - court[r][0]) * (court[r][3] - court[r][1]))   # small parts first
placed = []
for ref in todo:
    txt = ALIAS.get(ref, ref)
    x0, y0, x1, y1 = court[ref]
    bx0, by1 = px(x0, y0); bx1, by0 = px(x1, y1)                       # pixel box (y flipped)
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    tw, th = d.textbbox((0, 0), txt, font=FONT)[2:]
    g = 0.15 * S
    cands = []
    big = (bx1 - bx0) > 3 * tw and (by1 - by0) > 3 * th
    if big:                                                           # modules: inside, near a corner
        for fx in (0.5, 0.25, 0.75):
            for fy in (0.5, 0.3, 0.7):
                cands.append((bx0 + fx * (bx1 - bx0) - tw / 2, by0 + fy * (by1 - by0) - th / 2, 0))
    for k, (lx, ly) in enumerate([(bx1 + g, cy - th / 2), (bx0 - g - tw, cy - th / 2), (cx - tw / 2, by0 - g - th),
                                  (cx - tw / 2, by1 + g)]):
        cands.append((lx, ly, 0.5 + 0.1 * k))
    for dist in (1.2, 2.2, 3.4):                                      # further out, with a leader line
        for ang in range(0, 360, 30):
            r = dist * S
            lx = cx + r * np.cos(np.radians(ang)) - tw / 2
            ly = cy - r * np.sin(np.radians(ang)) - th / 2
            cands.append((lx, ly, 3 + dist * 3))
    best = None
    for lx, ly, pen in cands:
        m = 3
        c = cost(lx - m, ly - m, lx + tw + m, ly + th + m) + pen * 40
        if best is None or c < best[0]:
            best = (c, lx, ly)
    _, lx, ly = best
    lx, ly = int(lx), int(ly)
    near = (bx0 - g * 2 <= lx + tw and lx <= bx1 + g * 2 and by0 - g * 2 <= ly + th and ly <= by1 + g * 2)
    if not near:
        # leader from label edge to part centre
        tx = min(max(cx, lx), lx + tw); ty = min(max(cy, ly), ly + th)
        d.line([(tx, ty), (cx, cy)], fill=DARK, width=int(0.22 * S))
        d.line([(tx, ty), (cx, cy)], fill=CYAN, width=int(0.10 * S))
        r0 = 0.18 * S
        d.ellipse([cx - r0, cy - r0, cx + r0, cy + r0], fill=CYAN, outline=DARK)
    placed.append((lx, ly, txt))
    occ[max(ly - 4, 0):ly + th + 4, max(lx - 4, 0):lx + tw + 4] = True
    ii = np.cumsum(np.cumsum(np.pad(occ, ((1, 0), (1, 0))).astype(np.int32), 0), 1)
for lx, ly, txt in placed:
    d.text((lx, ly), txt, font=FONT, fill=CYAN, stroke_width=int(0.12 * S), stroke_fill=DARK)

# legend strip under the board
leg_h = int(2.4 * S)
out = Image.new('RGB', (W, H + leg_h), (20, 20, 20))
out.paste(im, (0, 0))
dl = ImageDraw.Draw(out)
LF = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', int(1.1 * S))
dl.text((int(1 * S), H + int(0.6 * S)), 'White = printed on the board.   ', font=LF, fill=(240, 240, 240))
w0 = dl.textbbox((0, 0), 'White = printed on the board.   ', font=LF)[2]
dl.text((int(1 * S) + w0, H + int(0.6 * S)), 'Blue = part reference added for this picture (not printed).',
        font=LF, fill=CYAN)
out.save(OUT)
print('labelled', len(placed), 'parts ->', OUT)
