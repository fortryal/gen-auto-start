import numpy as np
from PIL import Image, ImageDraw, ImageFont
MONO_VLSB = 0
MONO_HLSB = 3
_F = ImageFont.load_default()
class FrameBuffer:
    def __init__(self, buf, w, h, fmt):
        self.w, self.h = w, h; self.img = np.zeros((h, w), np.uint8)
    def fill(self, c): self.img[:] = c
    def fill_rect(self, x, y, w, h, c): self.img[max(y,0):y+h, max(x,0):x+w] = c
    def rect(self, x, y, w, h, c):
        self.img[y, x:x+w] = c; self.img[y+h-1, x:x+w] = c; self.img[y:y+h, x] = c; self.img[y:y+h, x+w-1] = c
    def pixel(self, x, y, c=None):
        if c is None:
            return int(self.img[y, x]) if 0 <= x < self.w and 0 <= y < self.h else 0
        self.img[y, x] = c
    def text(self, s, x, y, c=1):
        im = Image.new('1', (8 * len(s) + 8, 10), 0); d = ImageDraw.Draw(im)
        for i, ch in enumerate(s): d.text((i * 8, -1), ch, fill=1, font=_F)
        a = (np.frombuffer(im.convert('L').tobytes(), dtype=np.uint8).reshape(im.size[1], im.size[0]) > 0)[:8, :8 * len(s)]
        H, W = a.shape; W = min(W, self.w - x); H = min(H, self.h - y)
        if W <= 0 or H <= 0: return
        reg = self.img[y:y+H, x:x+W]; reg[a[:H, :W]] = c

# ---- crisp "photo" of the OLED for the manual: replays the drawing ops with a real monospace font ----
_ORIG_FILL, _ORIG_FILL_RECT, _ORIG_TEXT = FrameBuffer.fill, FrameBuffer.fill_rect, FrameBuffer.text
def _fill(self, c):
    self.ops = [('fill', c)]; _ORIG_FILL(self, c)
def _fill_rect(self, x, y, w, h, c):
    getattr(self, 'ops', []).append(('rect', x, y, w, h, c)); _ORIG_FILL_RECT(self, x, y, w, h, c)
def _text(self, s, x, y, c=1):
    if not hasattr(self, 'ops'): self.ops = []
    self.ops.append(('text', s, x, y, c)); _ORIG_TEXT(self, s, x, y, c)
FrameBuffer.fill, FrameBuffer.fill_rect, FrameBuffer.text = _fill, _fill_rect, _text
def render(self, scale=4):
    """Black background, white text; inverted bars white with black text. 16 characters fit each line."""
    W, H = self.w * scale, self.h * scale
    im = Image.new('RGB', (W, H), (0, 0, 0)); d = ImageDraw.Draw(im)
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf', int(8.4 * scale))
    col = lambda c: (255, 255, 255) if c else (0, 0, 0)
    for op in getattr(self, 'ops', []):
        if op[0] == 'fill': d.rectangle([0, 0, W, H], fill=col(op[1]))
        elif op[0] == 'rect':
            _, x, y, w, h, c = op; d.rectangle([x * scale, y * scale, (x + w) * scale - 1, (y + h) * scale - 1], fill=col(c))
        else:
            _, s, x, y, c = op
            for i, ch in enumerate(s):
                cx = (x + 8 * i) * scale
                if cx >= W: break
                d.text((cx + scale * 4, y * scale + scale * 4), ch, fill=col(c), font=font, anchor='mm')
    b = 3 * scale                                   # dark bezel so the white header stands out on a white page
    out = Image.new('RGB', (W + 2 * b, H + 2 * b), (60, 60, 60)); out.paste(im, (b, b))
    return out
FrameBuffer.render = render
