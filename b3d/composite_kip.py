"""Debate Reel: 'Kipping pull-ups don't count'. Strict rep vs kip from a side camera, then a split-screen vote."""
import sys, os, json, math, subprocess, functools
import numpy as np
sys.path.insert(0, "/home/claude/reel")
from render import (text_mask, paste_text, ease_out, ease_back, clamp, SANS_B, SANS_M, SANS_L, SCRIPT, W, H, FPS)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import soundfile as sf
from talking import SR, sfx_whoosh, sfx_hit

HERE = os.path.dirname(os.path.abspath(__file__))
FR = "/home/claude/b3d/frames"
CREAM = (240, 222, 186); GOLD = (236, 188, 84); INK = (25, 18, 8); RED = (232, 58, 44); CYAN = (110, 222, 236)
_src = open(os.path.join(HERE, "composite3.py")).read()
exec(_src[_src.index("def fit("):_src.index("def frame(fi):")], globals())
exec(_src[_src.index("def boom("):_src.index("def mix2(")], globals())

SAY = ["Kipping pull-ups don't count. Fight me.", "This is a strict pull-up. Slow, controlled, all lats.",
       "This is a kip. Your hips throw you up. Your lats just catch you.", "Kip fans say it builds conditioning.",
       "Strict fans say it's just swinging.", "Team strict, or team kip? Comment below."]
clips = [sf.read(f"/home/claude/tts/kp_{i}.wav")[0] for i in range(len(SAY))]
DURS = [len(c) / SR for c in clips]
GAPS = [0.3, 0.25, 0.35, 0.15, 0.3, 0.0]
STARTS = []; _t = 0.1
for d_, g_ in zip(DURS, GAPS): STARTS.append(_t); _t += d_ + g_
T_STRICT = STARTS[1] - 0.1
T_KIP = STARTS[2] - 0.1
T_SPLIT = STARTS[3] - 0.12
T_END = STARTS[5] - 0.1
TOTAL = STARTS[5] + DURS[5] + 1.1
NF = int(round(TOTAL * FPS))
T_FIGHT = STARTS[0] + DURS[0] * 0.72                 # "Fight me."

# ---------------- source frames ----------------
@functools.lru_cache(maxsize=64)
def load(path):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    return Image.fromarray(np.clip(a + g * np.array([255, 170, 40]) * 0.45, 0, 255).astype(np.uint8))

PMETA = {int(k): v for k, v in json.load(open(f"{FR}/K_pull_meta_0.json")).items()}
STRICT_SEQ = [0] * 6 + list(range(25)) + [24] * 10 + list(range(24, -1, -1)) + [0] * 4    # 70 frames, ~2.3 s a rep
STRICT_TOP = 6 + 24

def strict_k(lt): return STRICT_SEQ[int(lt * FPS) % len(STRICT_SEQ)]
def strict_reps(lt): n = int(lt * FPS); return n // len(STRICT_SEQ) + (1 if n % len(STRICT_SEQ) >= STRICT_TOP else 0)
def kip_k(lt): return int(lt * FPS) % 30
def kip_reps(lt): n = int(lt * FPS); return n // 30 + (1 if n % 30 >= 15 else 0)

def crop(src, cx, cy, w, h, out_w, out_h):
    if src.width != 1080:                                  # tolerate a different render size
        f = src.width / 1080.0; cx, cy, w, h = cx * f, cy * f, w * f, h * f
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    if x0 < 0 or y0 < 0 or x1 > src.width or y1 > src.height:
        pad = int(max(0, -x0, -y0, x1 - src.width, y1 - src.height)) + 2
        top = tuple(int(c) for c in np.asarray(src.crop((0, 0, src.width, 6))).reshape(-1, 3).mean(0))
        cv = Image.new("RGB", (src.width + 2 * pad, src.height + 2 * pad), top); cv.paste(src, (pad, pad))
        src, x0, y0, x1, y1 = cv, x0 + pad, y0 + pad, x1 + pad, y1 + pad
    return src.resize((out_w, out_h), Image.BICUBIC, box=(x0, y0, x1, y1))

# full-frame view of the K camera: character sits in the left half of the render, so recentre on it
FULL_CX, FULL_CY, FULL_W = 450.0, 826.0, 1174.0
def full_plate(path, zoom=1.0):
    src = load(path); w = FULL_W / zoom; h = w * H / W
    return crop(src, FULL_CX, FULL_CY, w, h, W, H), (FULL_CX - w / 2, FULL_CY - h / 2, W / w)

# split-screen panels
PW, PH, PY0 = 500, 760, 452
PX = [30, 550]
P_CX, P_CY, P_W = 520.0, 1090.0, 960.0
P_H = P_W * PH / PW
def panel_img(path):
    return crop(load(path), P_CX, P_CY, P_W, P_H, PW, PH)

yy, xx = np.mgrid[0:H, 0:W]
VIG = np.clip(1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2), 0.35, 1)[..., None]
TOPG = np.clip(1 - yy / 820.0, 0, 1)[..., None] ** 0.8 * 0.7
MUL = (VIG * (1 - TOPG)).astype(np.float32)
_g = (1 - np.clip(np.hypot((xx - W / 2) / (W * 0.95), (yy - 820) / (H * 0.62)), 0, 1))[..., None] ** 1.4
BG = Image.fromarray((np.array([7, 5, 4]) + (np.array([40, 28, 18]) - np.array([7, 5, 4])) * _g).astype(np.uint8))
PMASK = Image.new("L", (PW, PH), 0); ImageDraw.Draw(PMASK).rounded_rectangle([0, 0, PW - 1, PH - 1], radius=36, fill=255)
_py, _px = np.mgrid[0:PH, 0:PW]
PVIG = np.clip(1 - 0.5 * (((_px - PW / 2) / (PW * 0.8)) ** 2 + ((_py - PH / 2) / (PH * 0.8)) ** 2), 0.45, 1)[..., None].astype(np.float32)

# ---------------- text helpers ----------------
def shadow(im, mask, cx, cy, scale=1.0, a=0.6, blur=16, dy=6):
    if a <= 0 or scale <= 0.01: return
    if scale != 1.0: mask = mask.resize((max(1, int(mask.width * scale)), max(1, int(mask.height * scale))), Image.BILINEAR)
    pad = 50
    gm = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0); gm.paste(mask, (pad, pad))
    gm = gm.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(min(255, v * 1.6) * a))
    im.paste(Image.new("RGB", gm.size, (0, 0, 0)), (int(cx - mask.width / 2) - pad, int(cy - mask.height / 2) - pad + dy), gm)

def big(im, mask, cx, cy, scale=1.0, alpha=1.0, **kw):
    shadow(im, mask, cx, cy, scale, 0.65 * alpha)
    paste_text(im, mask, cx, cy, scale=scale, alpha=alpha, **kw)

def tag(im, text, y, a=1.0, size=42, col=CREAM):
    m = fit(text, SANS_B, size, 900, 7)
    shadow(im, m, W / 2, y, 1.0, 0.55 * a, blur=10, dy=3)
    paste_text(im, m, W / 2, y, alpha=a, color=col, glow=False)

def chip(im, text, cx, cy, a, col, size=38, fill=None, txt=None, w=None):
    """rounded label anywhere on screen"""
    if a <= 0: return
    m = text_mask(text, SANS_B, size, 3)
    bw = w or (m.width + 56); bh = size + 40
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], radius=int(bh / 2),
                         fill=(fill or (16, 12, 9)) + (int(238 * a),), outline=col + (int(255 * a),), width=4)
    im.paste(lay, (0, 0), lay)
    if m.width > bw - 30: m = m.resize((int(bw - 30), int(m.height * (bw - 30) / m.width)), Image.BILINEAR)
    paste_text(im, m, cx, cy + 2, alpha=a, color=txt or col, glow=False)

def counter(im, n, x0, y0, col, a, pop):
    if a <= 0: return
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([x0, y0, x0 + 190, y0 + 160], radius=26, fill=(12, 8, 6, int(215 * a)), outline=col + (int(255 * a),), width=4)
    im.paste(lay, (0, 0), lay)
    paste_text(im, text_mask("REPS", SANS_B, 28, 5), x0 + 95, y0 + 34, alpha=a, color=CREAM, glow=False)
    paste_text(im, fit(str(n), SANS_B, 96, 160, 0), x0 + 95, y0 + 100, scale=1 + 0.22 * pop, alpha=a, color=col)

def rings(im, pts, since, col=GOLD):
    if since < 0.1: return
    d = ImageDraw.Draw(im)
    for x, y in pts:
        r = 24 + 5 * math.sin(since * 9)
        d.ellipse([x - r - 4, y - r - 4, x + r + 4, y + r + 4], outline=(10, 7, 4), width=11)
        d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=6)
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 240, 200))

def curved_arrow(im, c, r, a0, a1, col, a=1.0, width=10):
    """arc from angle a0 to a1 (degrees, screen coords) with a head at a1"""
    if a <= 0: return
    a1e = a0 + (a1 - a0) * a
    d = ImageDraw.Draw(im)
    pts = [(c[0] + r * math.cos(math.radians(t)), c[1] + r * math.sin(math.radians(t))) for t in np.linspace(a0, a1e, 24)]
    d.line(pts, fill=(10, 7, 4), width=width + 8, joint="curve"); d.line(pts, fill=col, width=width, joint="curve")
    if a > 0.95:
        x, y = pts[-1]; px, py = pts[-3]; ang = math.atan2(y - py, x - px); s = 30
        tri = [(x + s * math.cos(ang), y + s * math.sin(ang)), (x + s * 0.8 * math.cos(ang + 2.3), y + s * 0.8 * math.sin(ang + 2.3)),
               (x + s * 0.8 * math.cos(ang - 2.3), y + s * 0.8 * math.sin(ang - 2.3))]
        d.polygon(tri, fill=col)

def cap(im, text, t0, dur, t, y=1182, per=4, size=56, maxw=860):
    if not (t0 - 0.05 <= t <= t0 + dur + 0.2): return
    words = text.split(); prog = clamp((t - t0) / dur)
    k = min(len(words), int(prog * len(words) * 1.03) + 1)
    cs = ((k - 1) // per) * per; shown = words[cs:cs + per]
    f = ImageFont.truetype(SANS_B, size); line = " ".join(shown); lw = f.getlength(line)
    if lw > maxw: f = ImageFont.truetype(SANS_B, int(size * maxw / lw)); lw = f.getlength(line)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([W / 2 - lw / 2 - 34, y - 18, W / 2 + lw / 2 + 34, y + 82], radius=30, fill=(0, 0, 0, 180))
    im.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(im); x = W / 2 - lw / 2
    for j, wd in enumerate(shown):
        idx = cs + j
        col = (255, 206, 90) if idx == k - 1 else ((250, 244, 232) if idx < k else (140, 132, 120))
        d.text((x + 3, y + 4), wd, font=f, fill=(0, 0, 0)); d.text((x, y), wd, font=f, fill=col)
        x += f.getlength(wd + " ")

HOOK1 = text_mask("KIPPING PULL-UPS", SANS_B, 96, 5)
HOOK2 = text_mask("DON'T COUNT", SANS_B, 150, 6)

# ---------------- frame ----------------
def full_section(t):
    """hook / strict / kip, full screen"""
    if t < T_STRICT:                                      # hook: kipping, counter racing
        lt = t; path = f"{FR}/K_kip_{kip_k(lt + 0.35):02d}.jpg"; zoom = 1.0 + 0.10 * (1 - ease_out(lt / 0.45)) + 0.03 * lt / T_STRICT
    elif t < T_KIP:
        lt = t - T_STRICT; path = f"{FR}/K_pull_{strict_k(lt):02d}.jpg"; zoom = 1.06 + 0.06 * (1 - ease_out(lt / 0.3)) + 0.04 * lt / (T_KIP - T_STRICT)
    else:
        lt = t - T_KIP; path = f"{FR}/K_kip_{kip_k(lt):02d}.jpg"; zoom = 1.06 + 0.06 * (1 - ease_out(lt / 0.3)) + 0.04 * lt / (T_SPLIT - T_KIP)
    im, (ox, oy, s) = full_plate(path, zoom)
    im = Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * MUL, 0, 255).astype(np.uint8))
    return im, lt, (ox, oy, s), path

def frame(fi):
    t = fi / FPS
    if t < T_SPLIT:
        im, lt, (ox, oy, s), path = full_section(t)
        if t < T_STRICT:
            tag(im, "UNPOPULAR OPINION", 272, 1.0, size=40)
            big(im, HOOK1, W / 2, 356, scale=min(1.0, 960 / HOOK1.width) * (1 + 0.05 * (1 - ease_out(t / 0.3))), color=CREAM, glow=False)
            big(im, HOOK2, W / 2, 470, scale=min(1.0, 900 / HOOK2.width) * (1 + 0.04 * (1 - ease_out(t / 0.3))), color=RED, glow=False)
            ft = t - T_FIGHT
            if ft > 0: chip(im, "FIGHT ME", W / 2, 1090, min(1.0, ease_back(ft / 0.22)), RED, size=50, txt=(255, 236, 224))
            n = kip_reps(t + 0.35); tp = t
            counter(im, n, 846, 760, CYAN, ease_out((t - 0.2) / 0.3), 0)
        elif t < T_KIP:
            k = strict_k(lt)
            big(im, text_mask("STRICT", SANS_B, 150, 8), W / 2, 330, scale=ease_back(lt / 0.28), shimmer=(lt - 0.3) / 1.0)
            words = ["SLOW", "CONTROLLED", "ALL LATS"]; wt = [1.05, 1.55, 2.35]
            for j, (w_, tw) in enumerate(zip(words, wt)):
                a = ease_back((lt - (STARTS[1] - T_STRICT) - tw + 0.15) / 0.22)
                chip(im, w_, [215, 520, 840][j], 1090, min(1.0, a), GOLD, size=36)
            if k >= 18:
                m = PMETA[k]
                pts = [((m[key][0] * 1080 - ox) * s, (m[key][1] * 1920 - oy) * s) for key in ("latL", "latR")]
                rings(im, pts, (k - 18) / FPS * 3 + 0.2)
            counter(im, strict_reps(lt), 846, 760, GOLD, 1.0, 0)
        else:
            k = kip_k(lt)
            big(im, text_mask("KIPPING", SANS_B, 150, 8), W / 2, 330, scale=ease_back(lt / 0.28), color=CYAN, glow=False)
            a1 = ease_out((lt - (STARTS[2] - T_KIP) - 1.0) / 0.3)
            a2 = ease_out((lt - (STARTS[2] - T_KIP) - 2.3) / 0.3)
            chip(im, "HIPS THROW YOU UP", 290, 1090, a1, CYAN, size=34)
            chip(im, "LATS JUST CATCH", 790, 1090, a2, GOLD, size=34)
            counter(im, kip_reps(lt), 846, 760, CYAN, 1.0, 0)
        if t >= T_STRICT and t < T_STRICT + 0.07:
            im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.25 * (1 - (t - T_STRICT) / 0.07))
        if t >= T_KIP and t < T_KIP + 0.07:
            im = Image.blend(im, Image.new("RGB", im.size, (210, 250, 255)), 0.25 * (1 - (t - T_KIP) / 0.07))
        for i in (1, 2): cap(im, SAY[i], STARTS[i], DURS[i], t)
        cap(im, SAY[0], STARTS[0], DURS[0], t, y=1182)
        return im

    # ---------- split screen: who's right? ----------
    lt = t - T_SPLIT; im = BG.copy()
    end = t >= T_END
    for side in (0, 1):
        x0 = PX[side]; slide = (1 - ease_out(lt / 0.3)) * (-1 if side == 0 else 1) * 300
        path = f"{FR}/K_pull_{strict_k(lt):02d}.jpg" if side == 0 else f"{FR}/K_kip_{kip_k(lt):02d}.jpg"
        p = np.asarray(panel_img(path)).astype(np.float32) * PVIG
        speaking = (side == 1 and STARTS[3] <= t < STARTS[4]) or (side == 0 and STARTS[4] <= t < STARTS[5])
        if not end and (STARTS[3] <= t < STARTS[5]) and not speaking: p *= 0.45
        im.paste(Image.fromarray(np.clip(p, 0, 255).astype(np.uint8)), (int(x0 + slide), PY0), PMASK)
        col = GOLD if side == 0 else CYAN
        pulse = 0.5 + 0.5 * math.sin(lt * 6 + side * math.pi) if end else (1.0 if speaking else 0.35)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0 + slide - 2, PY0 - 2, x0 + slide + PW + 1, PY0 + PH + 1], radius=38, outline=col, width=3 + int(4 * pulse))
        chip(im, "STRICT" if side == 0 else "KIP", x0 + slide + PW / 2, PY0 + 50, ease_out(lt / 0.3), col, size=40,
             fill=col, txt=INK)
        n = strict_reps(lt) if side == 0 else kip_reps(lt)
        paste_text(im, fit(f"{n} REP" + ("" if n == 1 else "S"), SANS_B, 44, 300, 3), x0 + slide + PW / 2, PY0 + PH - 52,
                   alpha=ease_out(lt / 0.3), color=col, glow=False)
    # VS badge
    va = ease_back((lt - 0.15) / 0.3)
    if va > 0.08:
        r = 62 * min(1.2, va); cx, cy = W / 2, PY0 + PH / 2
        d = ImageDraw.Draw(im)
        d.ellipse([cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6], fill=(10, 7, 4))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=RED)
        paste_text(im, text_mask("VS", SANS_B, int(54 * min(1.2, va)), 2), cx, cy + 3, color=(255, 246, 236), glow=False)
    # quotes
    qa = ease_back((t - STARTS[3] - 0.2) / 0.25) * (1 - ease_out((t - STARTS[4] + 0.05) / 0.15))
    if qa > 0 and not end: chip(im, "“BUILDS CONDITIONING”", PX[1] + PW / 2, PY0 + 150, min(1.0, qa), CYAN, size=30, w=470)
    qb = ease_back((t - STARTS[4] - 0.2) / 0.25) * (1 - ease_out((t - T_END + 0.05) / 0.15))
    if qb > 0 and not end: chip(im, "“IT'S JUST SWINGING”", PX[0] + PW / 2, PY0 + 150, min(1.0, qb), GOLD, size=30, w=470)
    if not end:
        tag(im, "THE DEBATE", 292, ease_out(lt / 0.2), size=40)
        big(im, fit("WHO'S RIGHT?", SANS_B, 130, 960, 6), W / 2, 380, scale=ease_back(lt / 0.3), shimmer=(lt - 0.3) / 1.2)
        for i in (3, 4): cap(im, SAY[i], STARTS[i], DURS[i], t, y=1236, size=50)
    else:
        et = t - T_END
        tag(im, "COMMENT YOUR TEAM", 292, ease_out(et / 0.2), size=42)
        big(im, fit("STRICT OR KIP?", SANS_B, 130, 960, 6), W / 2, 380, scale=ease_back(et / 0.3), shimmer=(et - 0.3) / 1.2)
        for side, (txt, col) in enumerate((("TEAM STRICT", GOLD), ("TEAM KIP", CYAN))):
            a = ease_back((et - 0.35 - side * 0.15) / 0.25)
            chip(im, txt, PX[side] + PW / 2, PY0 + PH - 140, min(1.0, a), col, size=40, fill=col, txt=INK, w=440)
        if et < 0.08: im = Image.blend(im, Image.new("RGB", im.size, (255, 244, 214)), 0.3 * (1 - et / 0.08))
    if lt < 0.08: im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.35 * (1 - lt / 0.08))
    return im

# ---------------- audio ----------------
def blip(f, g=0.3):
    tt = np.arange(int(0.09 * SR)) / SR
    return (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * 48) * g

def swoosh(d=0.32, g=1.0):
    n = int(d * SR); tt = np.arange(n) / SR; u = tt / d
    x = np.random.default_rng(5).standard_normal(n)
    y = np.zeros(n); a = 0.0
    for i in range(n):
        kf = 0.02 + 0.25 * math.sin(math.pi * u[i]); a += kf * (x[i] - a); y[i] = a
    return y * np.sin(math.pi * u) ** 1.5 * 0.5 * g

def limit(x, thr=0.93, hop=96):
    nb = len(x) // hop + 1
    pk = np.array([np.abs(x[i * hop:(i + 1) * hop]).max() if i * hop < len(x) else 0.0 for i in range(nb)])
    pk = np.maximum(pk, np.roll(pk, -1)); env = np.zeros(nb); e = 0.0
    for i in range(nb):
        e = max(pk[i], e * 0.93); env[i] = e
    g = np.minimum(1.0, thr / np.maximum(env, 1e-6))
    return x * np.interp(np.arange(len(x)), np.arange(nb) * hop + hop / 2, g)

def mix():
    n = int(TOTAL * SR); vo = np.zeros(n)
    for st, c in zip(STARTS, clips):
        i = int(st * SR); m = min(len(c), n - i); vo[i:i + m] += c[:m]
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[j:j + hop] ** 2)) for j in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    mus = beat2(TOTAL + 0.5, bpm=112)[:n]
    fl = int(0.5 * SR); mus[-fl:] *= np.linspace(1, 0, fl)
    out = vo * 1.8 + mus * 0.55 * (1 - 0.6 * np.repeat(env, hop)[:n])
    swo = swoosh()
    cues = [(0.0, boom(), 0.6), (T_FIGHT, sfx_hit(), 0.9), (T_STRICT - 0.08, sfx_whoosh(), 0.35),
            (T_KIP - 0.08, sfx_whoosh(), 0.35), (T_SPLIT, boom(), 0.7), (T_SPLIT, sfx_hit(), 0.6), (T_END, boom(), 0.5)]
    # swing whooshes on every kip, rep blips on both counters
    for t0, t1 in ((0.0, T_STRICT), (T_KIP, T_SPLIT)):
        off = 0.35 if t0 == 0 else 0.0; base = t0
        k = 0
        while True:
            ts = base + k * 1.0 - off + 0.05
            if ts >= t1: break
            if ts >= t0: cues.append((ts, swo, 0.5))
            tr = ts - 0.05 + 0.5
            if t0 <= tr < t1: cues.append((tr, blip(1100), 0.8))
            k += 1
    lt = 0.0
    prev_s, prev_k = 0, 0
    while T_STRICT + lt < T_KIP:
        s_ = strict_reps(lt)
        if s_ > prev_s: cues.append((T_STRICT + lt, blip(520, 0.45), 0.9)); prev_s = s_
        lt += 1 / FPS
    lt = 0.0; prev_s = prev_k = 0
    while T_SPLIT + lt < TOTAL - 0.3:
        s_, k_ = strict_reps(lt), kip_reps(lt)
        if s_ > prev_s: cues.append((T_SPLIT + lt, blip(520, 0.45), 0.7)); prev_s = s_
        if k_ > prev_k: cues.append((T_SPLIT + lt, blip(1100), 0.5)); prev_k = k_
        lt += 1 / FPS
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
        sf.write("/home/claude/b3d/audiok.wav", mix(), SR)
        print(round(TOTAL, 2), NF, [round(x, 2) for x in STARTS], "strict", round(T_STRICT, 2), "kip", round(T_KIP, 2),
              "split", round(T_SPLIT, 2), "end", round(T_END, 2))
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/kpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
