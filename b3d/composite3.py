import sys, os, json, math, subprocess
import numpy as np
sys.path.insert(0, "/home/claude/reel")
from render import (text_mask, paste_text, ease_out, ease_back, clamp, SANS_B, SANS_M, SANS_L, SCRIPT, W, H, FPS)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import soundfile as sf
import talking
from talking import build_audio, SR, sfx_whoosh, sfx_hit
talking.GAP = 0.22; talking.LEAD = 0.15

FR = "/home/claude/b3d/frames"
CREAM = (240, 222, 186); GOLD = (236, 188, 84)

SAY = ["Stop pulling with your arms.",
       "That's why you can't do a pull-up.",
       "The real engine is your lats. The biggest muscles on your back.",
       "Step one. Pull your shoulder blades down first. That's your lower traps.",
       "Step two. Drive your elbows to your hips. Now your lats and teres major take over.",
       "Follow for part two. I'm breaking down push-ups next."]

vo, STARTS, DURS, TOTAL = build_audio("/home/claude/tts/t", len(SAY))
NF = int(TOTAL * FPS)
SEC = [st - 0.15 for st in STARTS] + [TOTAL]
SEC[0] = 0.0

PULL = [0] * 4 + list(range(25)) + [24] * 8 + list(range(24, -1, -1)) + [0] * 4
SCAP = [0] * 4 + list(range(17)) + [16] * 10 + list(range(16, -1, -1)) + [0] * 4

# shots: (section, start fraction within section, cam, loop, loop offset)
SHOTS = [(0, 0.0, "A", "hang", 0),
         (1, 0.0, "C", "pull", 27),
         (2, 0.0, "A", "pull", 0), (2, 0.5, "C", "pull", 10),
         (3, 0.0, "A", "scap", 0), (3, 0.55, "C", "scap", 4),
         (4, 0.0, "A", "pull", 0), (4, 0.5, "C", "pull", 12),
         (5, 0.0, "A", "pull", 0)]
SHOT_T = [SEC[s] + f * (SEC[s + 1] - SEC[s]) for s, f, *_ in SHOTS] + [TOTAL]

HOOK_PTS = {"armL": [0.644, 0.444], "armR": [0.371, 0.439], "foreL": [0.676, 0.365], "foreR": [0.305, 0.354]}
META = {}
for cam in "AC":
    for mode in ("pull", "scap"):
        p = f"{FR}/{cam}_{mode}_meta_0.json"
        if os.path.exists(p): META[(cam, mode)] = {int(k): v for k, v in json.load(open(p)).items()}

# ---------- helpers ----------
yy, xx = np.mgrid[0:H, 0:W]
VIG = np.clip(1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2), 0.35, 1)[..., None]
TOPG = np.clip(1 - yy / 700.0, 0, 1)[..., None] * 0.55
MUL = (VIG * (1 - TOPG)).astype(np.float32)

import functools
@functools.lru_cache(maxsize=128)
def load_frame(cam, mode, k):
    im = Image.open(f"{FR}/{cam}_{mode}_{k:02d}.jpg").convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    a = a + g * np.array([255, 170, 40]) * 0.4
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

def shot_at(t):
    i = 0
    for j in range(len(SHOTS)):
        if t >= SHOT_T[j]: i = j
    return i

def plate(t):
    """3D plate for time t, with zoom; returns image and point mapper"""
    i = shot_at(t); sec, _, cam, mode, off = SHOTS[i]
    st = SHOT_T[i]; dt = t - st; dur = SHOT_T[i + 1] - st
    seq = {"pull": PULL, "scap": SCAP, "hang": [0]}[mode]
    k = seq[(int(round(dt * FPS)) + off) % len(seq)]
    src = load_frame(cam, "pull" if mode == "hang" else mode, k)
    base = W / src.width
    punch = 0.22 if i in (0, 1) else 0.07
    z = base * (1.0 + 0.05 * (dt / dur) + punch * (1 - ease_out(dt / (0.4 if i in (0, 1) else 0.25))))
    sw, sh = int(src.width * z), int(src.height * z)
    big = src.resize((sw, sh), Image.LANCZOS) if abs(z - 1) > 1e-3 else src
    ox, oy = (sw - W) // 2, (sh - H) // 2
    im = big.crop((ox, oy, ox + W, oy + H))
    if src.width < W: im = im.filter(ImageFilter.UnsharpMask(2, 60, 2))
    meta = HOOK_PTS if mode == "hang" else META.get((cam, mode), {}).get(k, {})
    def mp(key):
        if key not in meta: return None
        x, y = meta[key]; return (x * sw - ox, y * sh - oy)
    return im, mp, sec, dt, i

def fit(txt, font, size, maxw, track=0):
    m = text_mask(txt, font, size, track)
    return m if m.width <= maxw else m.resize((maxw, int(m.height * maxw / m.width)), Image.LANCZOS)

def title(im, lt, small, big, y=250, bigsize=112, delay=0.0):
    if small:
        paste_text(im, fit(small, SANS_B, 52, 900, 8), W / 2, y, alpha=ease_out((lt - delay) / 0.2), color=CREAM, glow=False)
    paste_text(im, fit(big, SANS_B, bigsize, 990, 6), W / 2, y + (105 if small else 0),
               scale=ease_back((lt - delay) / 0.3), shimmer=(lt - 0.4) / 1.2)

def _arrow(d, p0, p1, a):
    x0, y0 = p0; x1, y1 = p1
    L_ = math.hypot(x1 - x0, y1 - y0)
    if L_ < 1: return
    ux, uy = (x1 - x0) / L_, (y1 - y0) / L_
    tip = (x1 - ux * 30, y1 - uy * 30)                  # stop short of the target ring
    end = (x0 + (tip[0] - x0) * a, y0 + (tip[1] - y0) * a)
    d.line([p0, end], fill=(10, 7, 4), width=15); d.line([p0, end], fill=GOLD, width=8)
    if a > 0.9:
        hx, hy = tip; px, py = -uy, ux; s = 26
        tri = [(hx + ux * 6, hy + uy * 6), (hx - ux * s + px * s * 0.62, hy - uy * s + py * s * 0.62),
               (hx - ux * s - px * s * 0.62, hy - uy * s - py * s * 0.62)]
        big = [(x + (x - hx) * 0.25, y + (y - hy) * 0.25) for x, y in tri]
        d.polygon(big, fill=(10, 7, 4)); d.polygon(tri, fill=GOLD)

def label(im, lt, text, pts, side="both", anchor=None):
    """gold pill with arrows to the muscle. side: both | left | right (screen side)."""
    a = ease_out(lt / 0.35)
    pts = [p for p in pts if p is not None]
    if a <= 0 or not pts: return
    if side == "left": pts = [min(pts, key=lambda p: p[0])]
    if side == "right": pts = [max(pts, key=lambda p: p[0])]
    if anchor is None:
        if side == "both": anchor = (sum(p[0] for p in pts) / len(pts), min(1500, max(p[1] for p in pts) + 250))
        elif side == "left": anchor = (215, min(1500, pts[0][1] + 230))
        else: anchor = (W - 215, min(1500, pts[0][1] - 200))
    ax, ay = anchor
    d = ImageDraw.Draw(im)
    for p in pts:
        _arrow(d, (ax, ay), p, a)
        if a > 0.95:   # pulsing target ring on the muscle
            r = 20 + 4 * math.sin(lt * 9)
            d.ellipse([p[0] - r - 4, p[1] - r - 4, p[0] + r + 4, p[1] + r + 4], outline=(10, 7, 4), width=11)
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], outline=GOLD, width=6)
            d.ellipse([p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6], fill=(255, 236, 180))
    f = ImageFont.truetype(SANS_B, 54)
    tw = f.getlength(text); s = 0.7 + 0.3 * ease_back(lt / 0.3)
    bw, bh = (tw + 70) * s, 96 * s
    ax = max(bw / 2 + 24, min(W - bw / 2 - 24, ax))
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([ax - bw / 2, ay - bh / 2, ax + bw / 2, ay + bh / 2], radius=int(bh / 2),
                         fill=(18, 13, 8, int(240 * a)), outline=GOLD + (int(255 * a),), width=5)
    im.paste(layer, (0, 0), layer)
    paste_text(im, text_mask(text, SANS_B, int(54 * s)), ax, ay + 2, alpha=a, color=(255, 214, 110), glow=False)

def red_x(im, lt, c, size=200):
    a = ease_back(lt / 0.25)
    if a <= 0: return
    cx, cy = c; r = size * a
    sh = 14 * math.sin(lt * 70) * max(0, 1 - lt / 0.35)
    cx += sh
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    for w, col in ((70, (20, 0, 0, 230)), (46, (235, 40, 30, 255))):
        ld.line([(cx - r, cy - r), (cx + r, cy + r)], fill=col, width=w)
        ld.line([(cx - r, cy + r), (cx + r, cy - r)], fill=col, width=w)
    gl = lay.filter(ImageFilter.GaussianBlur(18)); im.paste(gl, (0, 0), gl); im.paste(lay, (0, 0), lay)

def pill(im, text, cy, a, plus=False, size=46, fill=(18, 13, 8), txt=(255, 214, 110)):
    if a <= 0: return
    m = text_mask(text, SANS_B, size, 4)
    pad = 70 if plus else 40
    bw, bh = m.width + 60 + pad, size + 46
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    x0 = W / 2 - bw / 2
    ld.rounded_rectangle([x0, cy - bh / 2, x0 + bw, cy + bh / 2], radius=int(bh / 2), fill=fill + (int(235 * a),),
                         outline=GOLD + (int(255 * a),), width=4)
    if plus:
        px, py, r = x0 + 48, cy, 15
        ld.line([(px - r, py), (px + r, py)], fill=txt + (int(255 * a),), width=7)
        ld.line([(px, py - r), (px, py + r)], fill=txt + (int(255 * a),), width=7)
    im.paste(lay, (0, 0), lay)
    paste_text(im, m, W / 2 + (pad - 40) / 2, cy + 2, alpha=a, color=txt, glow=False)

def caption(im, s, t):
    if not (STARTS[s] - 0.05 <= t <= STARTS[s] + DURS[s] + 0.25): return
    prog = clamp((t - STARTS[s]) / DURS[s])
    words = SAY[s].split(); k = min(len(words), int(prog * len(words) * 1.03) + 1)
    cs = ((k - 1) // 5) * 5; shown = words[cs:cs + 5]
    f = ImageFont.truetype(SANS_B, 58)
    line = " ".join(shown); lw = f.getlength(line)
    if lw > 1000: f = ImageFont.truetype(SANS_B, int(58 * 1000 / lw)); lw = f.getlength(line)
    y = 1650
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([W / 2 - lw / 2 - 34, y - 18, W / 2 + lw / 2 + 34, y + 84], radius=30, fill=(0, 0, 0, 170))
    im.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(im); x = W / 2 - lw / 2
    for j, wd in enumerate(shown):
        idx = cs + j
        col = (255, 206, 90) if idx == k - 1 else ((250, 244, 232) if idx < k else (140, 132, 120))
        d.text((x + 3, y + 4), wd, font=f, fill=(0, 0, 0)); d.text((x, y), wd, font=f, fill=col)
        x += f.getlength(wd + " ")

def button(im, lt, text, cy):
    a = ease_out(lt / 0.35)
    if a <= 0: return
    pulse = 1 + 0.035 * math.sin(lt * 7.5) if lt > 0.35 else 1
    m = text_mask(text, SANS_B, 56, 5)
    bw, bh = (m.width + 130) * pulse, 128 * pulse
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle([W / 2 - bw / 2, cy - bh / 2, W / 2 + bw / 2, cy + bh / 2], radius=int(bh / 2), fill=GOLD + (int(255 * a),))
    gl = layer.filter(ImageFilter.GaussianBlur(24)); im.paste(gl, (0, 0), gl); im.paste(layer, (0, 0), layer)
    paste_text(im, m, W / 2, cy + 3, scale=pulse, alpha=a, color=(25, 18, 8), glow=False)

def frame(fi):
    t = fi / FPS
    im, mp, sec, dt, shot = plate(t)
    a = np.asarray(im).astype(np.float32)
    a = a * MUL
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    lt = t - SEC[sec]
    if sec == 0:
        title(im, lt + 0.3, "STOP PULLING", "WITH YOUR ARMS", bigsize=112)
        pill(im, "PART 1 · 3D MUSCLE SERIES", 455, ease_out(lt / 0.3), size=36)
        for key, t0 in (("foreR", 0.35), ("foreL", 0.55)):
            p = mp(key)
            if p and lt > t0: red_x(im, lt - t0, p, 85)
        if 0.35 < lt < 0.45:
            im = Image.blend(im, Image.new("RGB", im.size, (120, 0, 0)), 0.25 * (1 - (lt - 0.35) / 0.1))
    elif sec == 1:
        title(im, lt + 0.1, "USE YOUR", "BACK INSTEAD", bigsize=124)
        pill(im, "PART 1 · 3D MUSCLE SERIES", 455, 1.0, size=36)
    elif sec == 2:
        title(im, lt, "THE REAL ENGINE", "YOUR LATS", bigsize=140)
        lat_t = t - (STARTS[2] + 1.9)
        if lat_t > 0: label(im, lat_t, "LATS", [mp("latL"), mp("latR")], "both")
    elif sec == 3:
        title(im, lt, "STEP 1", "SHOULDER BLADES DOWN", bigsize=96)
        tl = t - (STARTS[3] + 2.7)
        if tl > 0: label(im, tl, "LOWER TRAPS", [mp("trapL"), mp("trapR")], "both")
    elif sec == 4:
        title(im, lt, "STEP 2", "ELBOWS TO HIPS", bigsize=120)
        tl = t - (STARTS[4] + 2.9)
        if tl > 0:
            label(im, tl, "LATS", [mp("latL"), mp("latR")], "left")
            label(im, tl - 0.35, "TERES MAJOR", [mp("teresL"), mp("teresR")], "right")
    else:
        title(im, lt, None, "FOLLOW", y=270, bigsize=170)
        button(im, lt - 0.4, "PART 2: PUSH-UPS", 470)
        fa = ease_out((lt - 1.0) / 0.4)
        if fa > 0:
            pill(im, "SEND THIS TO A MATE WHO CAN'T DO ONE", 605, fa, size=34, txt=CREAM)
    ft = t - (STARTS[3] + 0.6)
    if 0 < ft < 3.4:
        fa = ease_back(ft / 0.35) if ft < 3.0 else 1 - ease_out((ft - 3.0) / 0.4)
        pill(im, "FOLLOW FOR PART 2", 1520, max(0, min(1, fa)), plus=True, size=44)
    st_ = t - (STARTS[4] + 0.5)
    if 0 < st_ < 3.4:
        fa = ease_back(st_ / 0.35) if st_ < 3.0 else 1 - ease_out((st_ - 3.0) / 0.4)
        pill(im, "SEND THIS TO YOUR GYM BUDDY", 1520, max(0, min(1, fa)), size=40)
    for s in range(len(SAY)):
        caption(im, s, t)
    # quick flash on section change
    if 0 < lt < 0.08 and sec > 0:
        im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.25 * (1 - lt / 0.08))
    return im

def boom(d=1.1):
    t = np.arange(int(d * SR)) / SR
    f = 58 * np.exp(-t * 2.2) + 30
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.2)
    click = np.random.default_rng(5).standard_normal(len(t)) * np.exp(-t * 60) * 0.35
    return (sub + click) * 0.9

def clap():
    n = int(0.18 * SR); rng = np.random.default_rng(7); x = rng.standard_normal(n)
    env = np.exp(-np.arange(n) / SR * 28)
    for k in (0.0, 0.011, 0.022):
        i = int(k * SR); env[i:i + 80] += 0.6
    y = x * env; y = y - np.convolve(y, np.ones(9) / 9, "same")
    return y * 0.22

def beat2(total, bpm=104):
    n = int(total * SR); y = np.zeros(n); spb = 60 / bpm
    kick = sfx_hit(0.32) * 1.0; cl = clap()
    rng = np.random.default_rng(3)
    hat = rng.standard_normal(int(0.04 * SR)) * np.exp(-np.arange(int(0.04 * SR)) / SR * 110) * 0.16
    hat = hat - np.convolve(hat, np.ones(6) / 6, "same")
    notes = [55, 55, 65.4, 49]
    b = 0
    while b * spb < total:
        i = int(b * spb * SR)
        if b % 2 == 0: y[i:i + len(kick)] += kick[:n - i]
        else: y[i:i + len(cl)] += cl[:n - i]
        for h in (0.5,):
            j = int((b + h) * spb * SR)
            if j < n: y[j:j + len(hat)] += hat[:n - j]
        if b % 4 == 0:
            f = notes[(b // 4) % 4]; L_ = int(spb * 4 * SR); tt = np.arange(min(L_, n - i)) / SR
            y[i:i + len(tt)] += 0.16 * np.sin(2 * np.pi * f * tt) * np.exp(-tt * 0.5)
        b += 1
    fade = np.ones(n); fl = int(0.8 * SR); fade[-fl:] = np.linspace(1, 0, fl)
    return y * fade

def mix2(vo, total, cues):
    n = len(vo)
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[i:i + hop] ** 2)) for i in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    duck = 1 - 0.6 * np.repeat(env, hop)[:n]
    out = vo * 1.05 + beat2(total)[:n] * 0.42 * duck
    wh, ht, bm = sfx_whoosh(), sfx_hit(), boom()
    for t, kind in cues:
        s_ = {"w": wh, "h": ht, "b": bm}[kind]; g = {"w": 0.35, "h": 0.5, "b": 0.75}[kind]
        i = int(max(0, t) * SR); m = min(len(s_), n - i)
        if m > 0: out[i:i + m] += s_[:m] * g
    return out / max(1.0, np.abs(out).max() / 0.95)

def cues():
    c = [(0.0, "h"), (0.35, "b"), (SEC[1] + 0.0, "b")]
    for j in range(1, len(SHOTS)):
        if j != 1: c.append((SHOT_T[j] - 0.12, "w"))
    for s in range(2, len(SAY)): c.append((SEC[s] + 0.02, "h"))
    return c

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        frame(int(float(sys.argv[2]) * FPS)).save(sys.argv[3])
    elif mode == "audio":
        sf.write("/home/claude/b3d/audio3.wav", mix2(vo, TOTAL, cues()), SR); print(TOTAL, NF)
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/tpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
