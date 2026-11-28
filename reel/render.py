import sys, math, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
SANS_B = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
SANS_M = "/usr/share/fonts/truetype/google-fonts/Poppins-Medium.ttf"
SANS_L = "/usr/share/fonts/truetype/google-fonts/Poppins-Light.ttf"
SCRIPT = "/home/claude/fonts/GreatVibes.ttf"

def ease_out(t): t = max(0, min(1, t)); return 1 - (1 - t) ** 3
def ease_back(t):
    t = max(0, min(1, t)); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2
def clamp(x, a=0, b=1): return max(a, min(b, x))

# ---------- gold text ----------
def gold_fill(w, h, shimmer=None):
    y = np.linspace(0, 1, h)[:, None]
    stops = np.array([[255, 236, 160], [214, 160, 64], [255, 222, 130], [176, 120, 40]])
    pos = np.array([0, 0.45, 0.7, 1.0])
    col = np.stack([np.interp(y[:, 0], pos, stops[:, i]) for i in range(3)], -1)
    arr = np.repeat(col[:, None, :], w, 1)
    if shimmer is not None:
        x = np.arange(w)[None, :]; yv = np.arange(h)[:, None]
        band = np.exp(-(((x + yv * 0.5) - shimmer * (w + h)) / (w * 0.06 + 20)) ** 2)
        arr = arr + (255 - arr) * band[..., None] * 0.85
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

_cache = {}
def text_mask(txt, font_path, size, track=0):
    key = (txt, font_path, size, track)
    if key in _cache: return _cache[key]
    f = ImageFont.truetype(font_path, size)
    if track:
        widths = [f.getlength(c) for c in txt]
        tw = int(sum(widths) + track * (len(txt) - 1)) + 40
    else:
        tw = int(f.getlength(txt)) + 80
    asc, desc = f.getmetrics()
    th = asc + desc + 60
    m = Image.new("L", (tw, th), 0)
    dr = ImageDraw.Draw(m)
    if track:
        x = 20
        for c, wd in zip(txt, widths):
            dr.text((x, 30), c, font=f, fill=255); x += wd + track
    else:
        dr.text((40, 30), txt, font=f, fill=255)
    m = m.crop(m.getbbox())
    _cache[key] = m
    return m

def paste_text(im, mask, cx, cy, scale=1.0, alpha=1.0, color=None, shimmer=None, glow=True, reveal=1.0):
    if alpha <= 0 or scale <= 0.01: return
    if scale != 1.0:
        mask = mask.resize((max(1, int(mask.width * scale)), max(1, int(mask.height * scale))), Image.LANCZOS)
    if reveal < 1.0:
        m = np.array(mask).astype(np.float32)
        edge = reveal * (mask.width + 60) - 30
        ramp = np.clip((edge - np.arange(mask.width)) / 30 + 0.5, 0, 1)
        mask = Image.fromarray((m * ramp[None, :]).astype(np.uint8))
    x = int(cx - mask.width / 2); y = int(cy - mask.height / 2)
    if glow:
        pad = 40
        gm = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0)
        gm.paste(mask, (pad, pad))
        gm = gm.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.55 * alpha))
        im.paste(Image.new("RGB", gm.size, (230, 170, 60)), (x - pad, y - pad), gm)
    fill = Image.new("RGB", mask.size, color) if color else gold_fill(mask.width, mask.height, shimmer)
    a = mask.point(lambda v: int(v * alpha)) if alpha < 1 else mask
    im.paste(fill, (x, y), a)
