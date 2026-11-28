"""December 30-day pull-up challenge Reel: 30 daily attempts as a time-lapse with a day counter, first rep on day 30."""
import sys, os, json, math, subprocess, functools
import numpy as np
sys.path.insert(0, "/home/claude/reel")
from render import (text_mask, paste_text, ease_out, ease_back, clamp, SANS_B, SANS_M, SANS_L, SCRIPT, W, H, FPS)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import soundfile as sf
from talking import SR, sfx_whoosh, sfx_hit

HERE = os.path.dirname(os.path.abspath(__file__))
FR = "/home/claude/b3d/frames"
AFR = os.environ.get("AFR", FR)                  # wide-shot frames
CREAM = (240, 222, 186); GOLD = (236, 188, 84); RED = (214, 46, 38); INK = (25, 18, 8)
_src = open(os.path.join(HERE, "composite3.py")).read()
exec(_src[_src.index("def fit("):_src.index("def frame(fi):")], globals())
exec(_src[_src.index("def boom("):_src.index("def beat2(")], globals())

# ---------------- timeline (on the beat grid) ----------------
BPM = 120.0; SPB = 60.0 / BPM
def B(b): return b * SPB
B_WEEK = [3, 10, 14, 18]; B_REST, B_TEST, B_TOP, B_CTA, B_END = 22, 23, 26, 29, 38
TOTAL = B(B_END); NF = int(round(TOTAL * FPS))
WEEKS = ["SCAP PULLS", "SLOW NEGATIVES", "TOP HOLDS", "PARTIAL PULLS"]
SLOTS = []                                       # (start, end, day, kind)
for i in range(7): SLOTS.append((B(3 + i), B(4 + i), i + 1, "try"))
for w in (1, 2, 3):
    for i in range(7): SLOTS.append((B(B_WEEK[w] + i / 2), B(B_WEEK[w] + (i + 1) / 2), 7 * w + i + 1, "try"))
    SLOTS.append((B(B_WEEK[w] + 3.5), B(B_WEEK[w] + 4), 7 * w + 7, "done"))
SLOTS.append((B(B_REST), B(B_TEST), 29, "rest"))
SLOTS.append((B(B_TEST), B(B_TOP), 30, "test"))
T_DAY = {}
for s_, e_, d_, k_ in SLOTS: T_DAY.setdefault(d_, s_)

def slot_at(t):
    for s in SLOTS:
        if s[0] <= t < s[1]: return s
    return None

def phase(t):
    if t < B(3): return "hook", t
    if t < B(B_REST): return "lapse", t - B(3)
    if t < B(B_TEST): return "rest", t - B(B_REST)
    if t < B(B_TOP): return "test", t - B(B_TEST)
    if t < B(B_CTA): return "win", t - B(B_TOP)
    return "cta", t - B(B_CTA)

SAY = ["Zero to your first pull-up, in 30 days.", "Week one. Scap pulls.", "Week two. Slow negatives.",
       "Week three. Top holds.", "Week four. Partial pulls.", "Day thirty.", "First pull-up.",
       "Starts December first. Comment IN, and follow for week one."]
clips = [sf.read(f"/home/claude/tts/dc_{i}.wav")[0] for i in range(len(SAY))]
DURS = [len(c) / SR for c in clips]
STARTS = [0.1, 0, B(10) + 0.08, B(14) + 0.08, B(18) + 0.08, B(B_TEST) + 0.05, B(B_TOP) + 0.22, B(B_CTA) + 0.12]
STARTS[1] = max(STARTS[0] + DURS[0] + 0.15, B(6))

T_CUT = 0.6
def peak(d): return 1.5 + 7.0 * (d - 1) / 27.0              # days 1..28: chin stays under the bar
def pct(k): return clamp(k / 12.0)                            # 100% = chin over the bar
def tri(p): return math.sin(math.pi * clamp(p)) ** 0.9

def motion(t):
    """-> (cam, frame k, best k so far)"""
    ph, lt = phase(t)
    if ph == "hook":                                          # cold open on the result, then back to day 1
        if t < T_CUT: return "C", 6.0 + 6.0 * ease_out(t / 0.5), 0.0
        return "A", 2.3 * tri((t - T_CUT) / (B(3) - T_CUT)), 0.0
    if ph == "lapse":
        s, e, d, kind = slot_at(t)
        if kind == "done": return "A", 0.0, peak(d)
        p = (t - s) / (e - s); prev = peak(d - 1) if d > 1 else 0.0
        return "A", peak(d) * tri(p), max(prev, peak(d) * tri(min(p, 0.5)))
    if ph == "rest": return "A", 0.0, peak(28)
    if ph == "test":                                          # slow rep; the drop lands as the chin clears the bar
        k = 12.0 * (lt / (B(B_TOP) - B(B_TEST))) ** 1.1
        return ("A" if k < 6.0 else "C"), k, max(peak(28), k)
    if ph == "win":                                           # finish the rep, hold the top, lower under control
        if lt < 0.95: return "A", 12.0 + 12.0 * ease_out(lt / 0.35), 24.0
        return "A", 12 + 12 * math.cos(math.pi * clamp((lt - 0.95) / 0.55)), 24.0
    return "A", 12 - 12 * math.cos(2 * math.pi * lt / B(2)), 24.0

SHIFT = 180                                                   # wide shot sits lower, under the headline
def view(t):
    ph, lt = phase(t)
    zoom = 1.0 + 0.03 * t / TOTAL; dx = dy = 0
    if ph == "hook":
        zoom += (0.04 + 0.06 * t / T_CUT) if t < T_CUT else 0.07 * (1 - ease_out((t - T_CUT) / 0.35))
    elif ph == "lapse":
        for b in B_WEEK[1:]:
            if 0 <= t - B(b) < 0.3: zoom += 0.05 * (1 - ease_out((t - B(b)) / 0.3))
    elif ph == "test":
        k = motion(t)[1]; zoom += 0.04 * lt / (B(B_TOP) - B(B_TEST)) + (0.02 + 0.08 * (k - 6) / 6 if k >= 6 else 0)
    elif ph == "win":
        zoom += 0.03 + 0.09 * (1 - ease_out(lt / 0.35))
        if lt < 0.3:
            amp = 16 * (1 - lt / 0.3); dx = int(amp * math.sin(lt * 95)); dy = int(amp * math.cos(lt * 80))
    else: zoom += 0.03 + 0.04 * (1 - ease_out(lt / 0.3))
    return zoom, dx, dy

yy, xx = np.mgrid[0:H, 0:W]
VIG = np.clip(1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2), 0.35, 1)[..., None]
TOPG = np.clip(1 - yy / 760.0, 0, 1)[..., None] * 0.62
MUL = (VIG * (1 - TOPG)).astype(np.float32)
TOPGC = np.clip(1 - yy / 840.0, 0, 1)[..., None] ** 0.7 * 0.82    # close-ups: darker headline zone
MULC = (VIG * (1 - TOPGC)).astype(np.float32)

@functools.lru_cache(maxsize=40)
def load(path):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    return Image.fromarray(np.clip(a + g * np.array([255, 170, 40]) * 0.4, 0, 255).astype(np.uint8))

def shot(cam, kf):
    kf = clamp(kf, 0, 24); k0 = int(kf); k1 = min(24, k0 + 1); fr = kf - k0
    p = (lambda k: f"{AFR}/A_pull_{k:02d}.jpg") if cam == "A" else (lambda k: f"{FR}/C_pull_{k:02d}.jpg")
    a = load(p(k0))
    return a if (fr < 0.03 or k1 == k0) else Image.blend(a, load(p(k1)), fr)

def plate(t):
    cam, k, _ = motion(t)
    zoom, dx, dy = view(t)
    src = shot(cam, k)
    z = (W / src.width) * zoom
    sw, sh = int(round(src.width * z)), int(round(src.height * z))
    big = src if (sw, sh) == src.size else src.resize((sw, sh), Image.BICUBIC)
    ox = min(max(0, (sw - W) // 2 + dx), sw - W)
    oy = (sh - H) // 2 + dy - (SHIFT if cam == "A" else 0)
    if oy < 0:
        pad = -oy
        top = tuple(int(c) for c in np.asarray(big.crop((0, 0, sw, 6))).reshape(-1, 3).mean(0))
        canvas = Image.new("RGB", (sw, sh + pad), top); canvas.paste(big, (0, pad))
        im = canvas.crop((ox, 0, ox + W, H))
    else:
        im = big.crop((ox, oy, ox + W, oy + H))
    if src.width < W: im = im.filter(ImageFilter.UnsharpMask(2, 60, 2))
    return im

# ---------------- headline blocks ----------------
def arrow_line(left, right, size, track=6):
    a = text_mask(left, SANS_B, size, track); b = text_mask(right, SANS_B, size, track)
    aw = int(size * 0.95); gap = int(size * 0.24); hgt = max(a.height, b.height)
    m = Image.new("L", (a.width + gap + aw + gap + b.width, hgt), 0)
    m.paste(a, (0, hgt - a.height)); d = ImageDraw.Draw(m)
    x0 = a.width + gap; cy = hgt * 0.5; th = max(6, int(size * 0.13))
    d.line([(x0, cy), (x0 + aw - th * 1.8, cy)], fill=255, width=th)
    d.polygon([(x0 + aw, cy), (x0 + aw - th * 2.7, cy - th * 2.0), (x0 + aw - th * 2.7, cy + th * 2.0)], fill=255)
    m.paste(b, (x0 + aw + gap, hgt - b.height))
    return m
HOOK1 = arrow_line("0", "1 PULL-UP", 116)
HOOK1_S = min(1.0, 930 / HOOK1.width)

def shadow(im, mask, cx, cy, scale=1.0, a=0.6, blur=16, dy=6):
    if a <= 0 or scale <= 0.01: return
    if scale != 1.0: mask = mask.resize((max(1, int(mask.width * scale)), max(1, int(mask.height * scale))), Image.BILINEAR)
    pad = 50
    gm = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0); gm.paste(mask, (pad, pad))
    gm = gm.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(min(255, v * 1.6) * a))
    im.paste(Image.new("RGB", gm.size, (0, 0, 0)), (int(cx - mask.width / 2) - pad, int(cy - mask.height / 2) - pad + dy), gm)

def big(im, mask, cx, cy, scale=1.0, alpha=1.0, **kw):
    """headline text with a soft dark shadow so it reads over anything"""
    shadow(im, mask, cx, cy, scale, 0.6 * alpha)
    paste_text(im, mask, cx, cy, scale=scale, alpha=alpha, **kw)

def tag(im, text, a=1.0, y=298, size=40):
    m = fit(text, SANS_B, size, 900, 7)
    shadow(im, m, W / 2, y, 1.0, 0.5 * a, blur=10, dy=3)
    paste_text(im, m, W / 2, y, alpha=a, color=CREAM, glow=False)

def hook_title(im, t, a):
    if a <= 0: return
    tag(im, "LOCK IN THIS DECEMBER", a * ease_out((t + 0.1) / 0.2), size=44)
    big(im, HOOK1, W / 2, 408, scale=HOOK1_S * ease_back((t + 0.12) / 0.28), alpha=a, shimmer=(t - 0.3) / 1.0)
    big(im, text_mask("IN 30 DAYS", SANS_B, 116, 6), W / 2, 536, scale=ease_back((t + 0.07) / 0.26), alpha=a,
        shimmer=(t - 0.5) / 1.0)

_MD = text_mask("DAY", SANS_B, 84, 6); _MMAX = text_mask("28", SANS_B, 196, 0)
DAY_X0 = W / 2 - (_MD.width + 30 + _MMAX.width) / 2
def day_block(im, day, since, a, label=None, lab_since=9.0, col=None):
    if a <= 0: return
    tag(im, "30-DAY PULL-UP CHALLENGE", a, size=38)
    mn = text_mask(str(day), SANS_B, 196, 0); cy = 432
    big(im, _MD, DAY_X0 + _MD.width / 2, cy + (mn.height - _MD.height) / 2, alpha=a, color=CREAM, glow=False)
    pop = 1 + 0.14 * (1 - ease_out(since / 0.12))
    big(im, mn, DAY_X0 + _MD.width + 30 + mn.width / 2, cy, scale=pop, alpha=a, color=col)
    if label: pill(im, label, 580, min(1.0, a * ease_back(lab_since / 0.22)), size=40)

# ---------------- progress gauge + 30-day strip ----------------
GX0, GX1, GY0, GY1 = 80, 124, 820, 1290
def gauge(im, best, live, a):
    if a <= 0: return
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([GX0 - 7, GY0 - 7, GX1 + 7, GY1 + 7], radius=28, fill=(12, 8, 6, int(205 * a)),
                         outline=GOLD + (int(220 * a),), width=3)
    yb = GY1 - (GY1 - GY0) * best
    if best > 0.02:
        ld.rounded_rectangle([GX0, yb, GX1, GY1], radius=min(20, int((GY1 - yb) / 2)), fill=GOLD + (int(255 * a),))
    yl = GY1 - (GY1 - GY0) * live
    ld.rounded_rectangle([GX0 - 14, yl - 4, GX1 + 14, yl + 4], radius=4, fill=(255, 246, 220, int(255 * a)))
    if best >= 0.999:
        gl = lay.filter(ImageFilter.GaussianBlur(14)); im.paste(gl, (0, 0), gl)
    im.paste(lay, (0, 0), lay)
    m = text_mask("CHIN OVER BAR", SANS_B, 30, 3)
    paste_text(im, m, GX0 - 7 + m.width / 2, GY0 - 38, alpha=a, color=CREAM, glow=False)
    mp = text_mask(f"{int(round(best * 100))}%", SANS_B, 44, 1)
    paste_text(im, mp, GX1 + 26 + mp.width / 2, min(max(yb, GY0 + 22), GY1 - 22), alpha=a, color=(255, 214, 110), glow=False)

SX0, SX1, SY0, SEGH = 80, 850, 1372, 54
GROUPS = [7, 7, 7, 7, 2]; GGAP, IGAP = 18, 4
SEGW = (SX1 - SX0 - GGAP * (len(GROUPS) - 1) - IGAP * (30 - len(GROUPS))) / 30.0
SEGX = []; GSPAN = []
_x = SX0
for gi, n_ in enumerate(GROUPS):
    g0 = _x
    for j in range(n_):
        SEGX.append(_x); _x += SEGW + (IGAP if j < n_ - 1 else 0)
    GSPAN.append((g0, _x)); _x += GGAP
GLAB = ["WK 1", "WK 2", "WK 3", "WK 4", "TEST"]

def strip(im, day, a, flash_group=-1, all_done=False):
    if a <= 0: return
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([SX0 - 24, SY0 - 22, SX1 + 24, SY0 + SEGH + 64], radius=26, fill=(12, 8, 6, int(200 * a)),
                         outline=GOLD + (int(170 * a),), width=3)
    for i in range(30):
        d = i + 1; x = SEGX[i]; gi = min(4, i // 7)
        if all_done or d < day or gi == flash_group:
            col = (255, 240, 200) if gi == flash_group else GOLD
            ld.rounded_rectangle([x, SY0, x + SEGW, SY0 + SEGH], radius=6, fill=col + (int(255 * a),))
        elif d == day:
            ld.rounded_rectangle([x - 2, SY0 - 9, x + SEGW + 2, SY0 + SEGH + 3], radius=7, fill=(255, 244, 214, int(255 * a)))
        else:
            ld.rounded_rectangle([x, SY0, x + SEGW, SY0 + SEGH], radius=6, fill=(46, 37, 28, int(255 * a)),
                                 outline=(104, 84, 54, int(255 * a)), width=2)
    im.paste(lay, (0, 0), lay)
    cur = 4 if all_done else min(4, (day - 1) // 7)
    for gi, (g0, g1) in enumerate(GSPAN):
        col = CREAM if gi == cur else (GOLD if gi < cur else (124, 112, 98))
        paste_text(im, text_mask(GLAB[gi], SANS_B, 30, 3), (g0 + g1) / 2, SY0 + SEGH + 32, alpha=a, color=col, glow=False)

def cap(im, text, t0, dur, t, y=1236, per=3, size=58, maxw=700):
    if not (t0 - 0.05 <= t <= t0 + dur + 0.2): return
    words = text.split(); prog = clamp((t - t0) / dur)
    k = min(len(words), int(prog * len(words) * 1.03) + 1)
    cs = ((k - 1) // per) * per; shown = words[cs:cs + per]
    f = ImageFont.truetype(SANS_B, size); line = " ".join(shown); lw = f.getlength(line)
    if lw > maxw: f = ImageFont.truetype(SANS_B, int(size * maxw / lw)); lw = f.getlength(line)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([W / 2 - lw / 2 - 34, y - 18, W / 2 + lw / 2 + 34, y + 84], radius=30, fill=(0, 0, 0, 175))
    im.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(im); x = W / 2 - lw / 2
    for j, wd in enumerate(shown):
        idx = cs + j
        col = (255, 206, 90) if idx == k - 1 else ((250, 244, 232) if idx < k else (140, 132, 120))
        d.text((x + 3, y + 4), wd, font=f, fill=(0, 0, 0)); d.text((x, y), wd, font=f, fill=col)
        x += f.getlength(wd + " ")

# ---------------- confetti ----------------
_cr = np.random.default_rng(21); NCONF = 170
C_SIDE = _cr.integers(0, 2, NCONF)
C_VX = _cr.uniform(250, 950, NCONF) * np.where(C_SIDE == 0, 1, -1)
C_VY = -_cr.uniform(900, 2000, NCONF)
C_X0 = np.where(C_SIDE == 0, -20.0, W + 20.0); C_Y0 = _cr.uniform(1000, 1300, NCONF)
C_SZ = _cr.uniform(14, 30, NCONF); C_ROT = _cr.uniform(0, 6.28, NCONF); C_W = _cr.uniform(-9, 9, NCONF)
C_FL = _cr.uniform(4, 11, NCONF); C_DELAY = _cr.uniform(0, 0.22, NCONF)
C_COL = [(236, 188, 84), (255, 236, 180), (255, 84, 60), (255, 255, 255), (110, 222, 236)]
def confetti(im, lt):
    if lt <= 0: return
    d = ImageDraw.Draw(im)
    for i in range(NCONF):
        tt = lt - C_DELAY[i]
        if tt <= 0: continue
        q = (1 - math.exp(-0.9 * tt)) / 0.9
        x = C_X0[i] + C_VX[i] * q; y = C_Y0[i] + C_VY[i] * q + 350 * tt * tt
        if y > H + 40 or x < -60 or x > W + 60: continue
        ang = C_ROT[i] + C_W[i] * tt; w_ = C_SZ[i]; h_ = C_SZ[i] * 0.55 * abs(math.cos(C_FL[i] * tt)) + 3
        ca, sa = math.cos(ang), math.sin(ang)
        d.polygon([(x + ca * px - sa * py, y + sa * px + ca * py)
                   for px, py in ((-w_ / 2, -h_ / 2), (w_ / 2, -h_ / 2), (w_ / 2, h_ / 2), (-w_ / 2, h_ / 2))], fill=C_COL[i % 5])

# ---------------- frame ----------------
def frame(fi):
    t = fi / FPS
    ph, lt = phase(t)
    cam, k, bestk = motion(t)
    arr = np.asarray(plate(t)).astype(np.float32) * (MULC if cam == "C" else MUL)
    if ph == "rest":
        lum = arr.mean(-1, keepdims=True); arr = arr * 0.4 + lum * 0.16
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if ph in ("win", "cta"): confetti(im, t - B(B_TOP))

    hook_title(im, t, 1 - ease_out((t - (B(3) - 0.12)) / 0.12))
    a_day = ease_out((t - (B(3) - 0.04)) / 0.15)
    if ph in ("hook", "lapse", "rest", "test") and a_day > 0:
        s = slot_at(t) or SLOTS[0]
        d = s[2]
        if d <= 28:
            w = (d - 1) // 7; lab = f"WEEK {w + 1} · {WEEKS[w]}"; ls = t - B(B_WEEK[w])
        elif d == 29: lab, ls = "REST DAY", lt
        else: lab, ls = "TEST DAY", lt
        day_block(im, d, t - T_DAY[d], a_day, lab, ls)
    elif ph == "win":
        tag(im, "DAY 30", ease_out(lt / 0.15), size=44)
        big(im, fit("FIRST PULL-UP", SANS_B, 128, 940, 6), W / 2, 420, scale=ease_back(lt / 0.3), shimmer=(lt - 0.3) / 1.0)
    elif ph == "cta":
        tag(im, "STARTS DECEMBER 1", ease_out(lt / 0.15), size=52)
        big(im, fit("ARE YOU IN?", SANS_B, 150, 900, 6), W / 2, 425, scale=ease_back(lt / 0.3), shimmer=(lt - 0.3) / 1.2)
        button(im, lt - 1.25, "COMMENT “IN”", 1200)
        pill(im, "FOLLOW FOR WEEK 1", 1335, min(1.0, ease_back((lt - 2.25) / 0.3)), plus=True, size=44)
        pill(im, "SEND TO YOUR GYM PARTNER", 1440, ease_out((lt - 3.0) / 0.35), size=34, txt=CREAM)

    a_ui = ease_out((t - 0.8) / 0.4) * (1 - ease_out((t - (B(B_CTA) - 0.05)) / 0.2))
    if a_ui > 0:
        if ph == "hook": day, fg, done = 0, -1, False
        elif ph in ("win", "cta"): day, fg, done = 30, -1, True
        else:
            s = slot_at(t); day = s[2]; done = False
            fg = (day - 1) // 7 if s[3] == "done" else -1
        gauge(im, pct(bestk), pct(k), a_ui)
        strip(im, day, a_ui, fg, done)
    cap(im, SAY[0], STARTS[0], DURS[0], t)

    if ph == "lapse":
        for b in B_WEEK[1:]:
            ft = t - B(b)
            if 0 <= ft < 0.07: im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.2 * (1 - ft / 0.07))
    if ph == "hook" and 0 <= t - T_CUT < 0.09:
        im = Image.blend(im, Image.new("RGB", im.size, (255, 244, 214)), 0.45 * (1 - (t - T_CUT) / 0.09))
    if ph == "win" and lt < 0.16:
        im = Image.blend(im, Image.new("RGB", im.size, (255, 244, 214)), 0.7 * (1 - lt / 0.16))
    return im

# ---------------- audio: original beat that builds week by week ----------------
def blip(f):
    tt = np.arange(int(0.09 * SR)) / SR
    return (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * 48) * 0.32

def bell(f, d=0.8, g=0.22):
    tt = np.arange(int(d * SR)) / SR
    return sum(np.sin(2 * np.pi * f * m * tt) * np.exp(-tt * (4 + 3 * j)) * a
               for j, (m, a) in enumerate([(1, 1.0), (2.01, 0.45), (3.0, 0.2)])) * g

def hat(g=1.0, d=0.035):
    n = int(d * SR); x = np.random.default_rng(3).standard_normal(n) * np.exp(-np.arange(n) / SR * 120)
    return (x - np.convolve(x, np.ones(6) / 6, "same")) * 0.15 * g

def snare():
    n = int(0.14 * SR); tt = np.arange(n) / SR
    x = np.random.default_rng(9).standard_normal(n) * np.exp(-tt * 30)
    return ((x - np.convolve(x, np.ones(5) / 5, "same")) * 0.5 + np.sin(2 * np.pi * 185 * tt) * np.exp(-tt * 40) * 0.5) * 0.3

def sub(f, d):
    tt = np.arange(int(d * SR)) / SR
    return np.sin(2 * np.pi * f * tt + 0.7 * np.sin(2 * np.pi * f * tt)) * np.exp(-tt * 3.0) * np.minimum(1, tt * 200) * 0.24

def thump(g=1.0):
    tt = np.arange(int(0.22 * SR)) / SR
    return np.sin(2 * np.pi * (62 * np.exp(-tt * 9) + 38) * tt) * np.exp(-tt * 16) * 0.7 * g

def riser(d):
    n = int(d * SR); tt = np.arange(n) / SR; u = tt / d
    x = np.random.default_rng(12).standard_normal(n); y = np.zeros(n); a = 0.0
    for i in range(n):
        kf = 0.01 + 0.45 * u[i] ** 2; a += kf * (x[i] - a); y[i] = x[i] - a if u[i] > 0.5 else a
    tone = np.sin(2 * np.pi * np.cumsum(180 * 2 ** (3.0 * u)) / SR)
    return (y * 0.3 + tone * 0.16) * u ** 1.6

def crash():
    n = int(1.4 * SR); tt = np.arange(n) / SR
    x = np.random.default_rng(14).standard_normal(n)
    return (x - np.convolve(x, np.ones(4) / 4, "same")) * np.exp(-tt * 3.2) * 0.22

PENTA = [0, 3, 5, 7, 10]
def day_note(d):
    o, deg = divmod((d - 1) // 2, 5)
    return 220.0 * 2 ** ((PENTA[deg] + 12 * o) / 12)
def hz(semi_from_a4): return 440.0 * 2 ** (semi_from_a4 / 12)

def music():
    n = int(TOTAL * SR) + SR; y = np.zeros(n)
    def add(sig, t, g=1.0):
        i = int(t * SR)
        if 0 <= i < n:
            m = min(len(sig), n - i); y[i:i + m] += sig[:m] * g
    kick = sfx_hit(0.32)
    add(sub(55, 1.6), 0.0, 0.7)
    for b8 in range(2, 6): add(hat(0.6), B(b8 / 2))                         # hook: quiet pulse
    for b in range(3, 22):                                                   # the four training weeks
        wk = 0 if b < 10 else (b - 10) // 4 + 1
        add(kick, B(b), 0.8 + 0.05 * wk)
        add(hat(0.7), B(b + 0.5))
        if wk >= 1:
            add(hat(0.8), B(b))
            if (b - 10) % 4 in (1, 3): add(clap(), B(b), 1.0)
        if wk >= 2:
            for q in (0.25, 0.75): add(hat(0.5), B(b + q))
            for q in (0, 0.5): add(sub(55 if (b - 14) % 4 < 2 else 65.41, SPB * 0.5), B(b + q), 0.9)
        if wk >= 3:
            arp = [0, 3, 7, 12]
            for q in range(4): add(bell(hz(arp[q] + (12 if (b - 18) % 2 else 0)), 0.3, 0.12), B(b + q / 4))
    for i in range(8):                                                       # snare roll into the rest day
        add(snare(), B(21 + i / 8), 0.35 + 0.08 * i)
    add(thump(0.8), B(22)); add(thump(0.5), B(22) + 0.17)                  # rest day: heartbeat only
    for j, b in enumerate((23, 24, 25)):                                     # test day: heartbeat + riser
        add(thump(0.9 + 0.1 * j), B(b)); add(thump(0.6), B(b) + 0.17)
        add(thump(0.55), B(b + 0.5)) if j == 2 else None
    add(riser(B(3) - 0.04), B(23), 1.0)
    add(boom(), B(B_TOP), 0.8); add(crash(), B(B_TOP), 0.8)                  # the drop
    for s_ in (-9, -5, -2, 3, 7): add(bell(hz(s_), 1.6, 0.11), B(B_TOP))     # C major stab
    prog = [(65.41, [3, 7, 10, 7]), (49.0, [2, 5, 10, 5]), (55.0, [0, 3, 7, 3]), (43.65, [0, 3, 8, 3])]  # C G Am F
    for b in range(B_TOP, B_END):
        root, arp = prog[((b - B_TOP) // 2) % 4]
        add(kick, B(b), 0.9); add(hat(0.8), B(b)); add(hat(0.7), B(b + 0.5))
        if (b - B_TOP) % 2 == 1: add(clap(), B(b), 1.0)
        if (b - B_TOP) % 2 == 0: add(sub(root, SPB * 2), B(b), 1.0)
        for q in range(2): add(bell(hz(arp[(2 * ((b - B_TOP) % 2) + q) % 4]), 0.5, 0.13), B(b + q / 2))
    y = y[:int(TOTAL * SR)]
    fl = int(0.45 * SR); y[-fl:] *= np.linspace(1, 0, fl)
    return y

def limit(x, thr=0.93, hop=96):
    """peak limiter: one block of look-ahead, ~50 ms release"""
    nb = len(x) // hop + 1
    pk = np.array([np.abs(x[i * hop:(i + 1) * hop]).max() if i * hop < len(x) else 0.0 for i in range(nb)])
    pk = np.maximum(pk, np.roll(pk, -1)); env = np.zeros(nb); e = 0.0
    for i in range(nb):
        e = max(pk[i], e * 0.93); env[i] = e
    g = np.minimum(1.0, thr / np.maximum(env, 1e-6))
    return x * np.interp(np.arange(len(x)), np.arange(nb) * hop + hop / 2, g)

def mix():
    n = int(TOTAL * SR)
    vo = np.zeros(n)
    for st, c in zip(STARTS, clips):
        i = int(st * SR); m = min(len(c), n - i); vo[i:i + m] += c[:m]
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[j:j + hop] ** 2)) for j in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    duck = 1 - 0.6 * np.repeat(env, hop)[:n]
    out = vo * 1.6 + music()[:n] * 0.75 * duck
    cues = [(0.0, boom(), 0.65), (T_CUT - 0.12, sfx_whoosh(), 0.4), (T_CUT, sfx_hit(), 0.5)]
    for s, e, d, kind in SLOTS:
        if kind == "try": cues.append((s, blip(day_note(d)), 0.65))
        elif kind == "done": cues.append((s, bell(hz(12), 0.5, 0.2), 1.0))
    for b in B_WEEK[1:]: cues.append((B(b) - 0.08, sfx_whoosh(), 0.3))
    cues += [(B(B_CTA) - 0.06, sfx_whoosh(), 0.32)]
    for t, s_, g in cues:
        i = int(max(0, t) * SR); m = min(len(s_), n - i)
        if m > 0: out[i:i + m] += s_[:m] * g
    return np.clip(limit(out), -0.98, 0.98)

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        frame(int(float(sys.argv[2]) * FPS)).save(sys.argv[3])
    elif mode == "sheet":
        ts = [float(x) for x in sys.argv[2].split(",")]; tw = int(sys.argv[4]) if len(sys.argv) > 4 else 300
        th = tw * H // W; o = Image.new("RGB", (tw * len(ts), th))
        for i, t in enumerate(ts): o.paste(frame(int(t * FPS)).resize((tw, th), Image.LANCZOS), (i * tw, 0))
        o.save(sys.argv[3], quality=90)
    elif mode == "audio":
        sf.write("/home/claude/b3d/audiod.wav", mix(), SR); print(TOTAL, NF, [round(x, 2) for x in STARTS])
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/dpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
