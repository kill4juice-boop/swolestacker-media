"""'Dear Santa' gym wish-list trend Reel: each wish lights up a muscle on the 3D back."""
import sys, os, json, math, subprocess, functools
import numpy as np
sys.path.insert(0, "/home/claude/reel")
from render import (text_mask, paste_text, ease_out, ease_back, clamp, SANS_B, SANS_M, SANS_L, SCRIPT, W, H, FPS)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import soundfile as sf
from talking import SR, sfx_whoosh, sfx_hit

HERE = os.path.dirname(os.path.abspath(__file__))
FR = "/home/claude/b3d/frames"
CREAM = (240, 222, 186); GOLD = (236, 188, 84); RED = (214, 46, 38)
_src = open(os.path.join(HERE, "composite3.py")).read()
exec(_src[_src.index("def fit("):_src.index("def frame(fi):")], globals())
exec(_src[_src.index("def boom("):_src.index("def beat2(")], globals())

# ---------------- voiceover-driven timeline ----------------
SAY = ["Dear Santa, all I want for Christmas is a back like this.", "Wide lats.", "Capped rear delts.",
       "Traps so big I lose my neck.", "Lower traps that actually switch on.", "And a teres major. Yes, that's a real muscle.",
       "But mostly... my first pull-up.", "Santa said no.",
       "So I made a 30-day plan instead. It's in my bio. Send this to whoever's buying your presents."]
clips = [sf.read(f"/home/claude/tts/ds_{i}.wav")[0] for i in range(len(SAY))]
DURS = [len(c) / SR for c in clips]
GAPS = [0.2, 0.12, 0.12, 0.12, 0.12, 0.25, 0.45, 0.35, 0.0]
STARTS = []; _t = 0.1
for d_, g_ in zip(DURS, GAPS): STARTS.append(_t); _t += d_ + g_
WISHES = [("lat", "WIDE LATS", ("latL", "latR")),
          ("delt", "CAPPED REAR DELTS", ("deltL", "deltR")),
          ("traps", "TRAPS SO BIG I LOSE MY NECK", ("trapallL", "trapallR")),
          ("lowtrap", "LOWER TRAPS THAT SWITCH ON", ("lowtrapL", "lowtrapR")),
          ("teres", "A TERES MAJOR (IT'S REAL)", ("teresL", "teresR"))]
T_WISH = STARTS[1:6] + [STARTS[6]]          # wish i runs T_WISH[i] .. T_WISH[i+1]
T_W0 = T_WISH[0]
T_PANEL = T_W0 - 0.35
T_PULL = STARTS[6] - 0.05                   # "but mostly... my first pull-up"
T_TOP = STARTS[6] + 1.45                    # chin clears the bar on "pull-up"
T_NO = STARTS[7] - 0.08                     # "Santa said no."
T_PLAN = STARTS[8] - 0.1                    # twist: the plan
T_SEND = STARTS[8] + 3.35                   # "send this to..."
TOTAL = STARTS[8] + DURS[8] + 0.75
NF = int(TOTAL * FPS)
CAPTIONED = (0, 6, 8)                        # wish lines are captioned by the list itself
STROBE = ["lat", "delt", "traps", "lowtrap", "teres"]

def wish_at(t):
    for i in range(len(WISHES)):
        if T_WISH[i] <= t < T_WISH[i + 1]: return i, t - T_WISH[i]
    return None, 0.0

META = json.load(open(f"{FR}/Q_meta.json"))
yy, xx = np.mgrid[0:H, 0:W]
VIG = np.clip(1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2), 0.35, 1)[..., None]
TOPG = np.clip(1 - yy / 760.0, 0, 1)[..., None] * 0.62
MUL = (VIG * (1 - TOPG)).astype(np.float32)

@functools.lru_cache(maxsize=96)
def load(path):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    return Image.fromarray(np.clip(a + g * np.array([255, 170, 40]) * 0.4, 0, 255).astype(np.uint8))

PULL = [0] * 6 + list(range(25)) + [24] * 10 + list(range(24, -1, -1))
def shot(t):
    """returns (image path, zoom extra, wish index or None)"""
    if t < T_W0:                                       # hook: every muscle flashes on, fast
        nm = STROBE[int(t / 0.3) % len(STROBE)]
        return f"{FR}/Q_{nm}_8.jpg", 0.10 * (1 - ease_out(t / 0.5)), None
    if t < T_PULL:
        i, lt = wish_at(t)
        k = max(1, min(8, 1 + int(lt * FPS)))
        return f"{FR}/Q_{WISHES[i][0]}_{k}.jpg", 0.05 * (1 - ease_out(lt / 0.25)), i
    if t < T_NO:                                       # one slow rep, chin over the bar on "pull-up", hold
        lt = t - T_PULL; k = int(24 * clamp((lt - 0.25) / (T_TOP - T_PULL - 0.25)))
        return f"{FR}/A_pull_{k:02d}.jpg", 0.12 * (1 - ease_out(lt / 0.4)), None
    if t < T_PLAN:                                     # dropped back to a dead hang
        return f"{FR}/A_pull_00.jpg", 0.0, None
    lt = t - T_PLAN
    return f"{FR}/A_pull_{PULL[int(lt * FPS) % len(PULL)]:02d}.jpg", 0.08 * (1 - ease_out(lt / 0.35)), None

def plate(t):
    path, punch, wi = shot(t)
    src = load(path)
    z = (W / src.width) * (1.0 + 0.04 * t / TOTAL + punch)
    sw, sh = int(src.width * z), int(src.height * z)
    big = src.resize((sw, sh), Image.LANCZOS) if abs(z - 1) > 1e-3 else src
    ox, oy = (sw - W) // 2, (sh - H) // 2
    if src.width < W:                                   # wide shots: drop the body below the headline
        oy -= 190
        top = tuple(int(c) for c in np.asarray(big)[:8].reshape(-1, 3).mean(0))
        canvas = Image.new("RGB", (sw, sh + 400), top); canvas.paste(big, (0, 200))
        im = canvas.crop((ox, oy + 200, ox + W, oy + 200 + H))
        im = im.filter(ImageFilter.UnsharpMask(2, 60, 2))
    else:
        im = big.crop((ox, oy, ox + W, oy + H))
    mp = lambda key: (META[key][0] * sw - ox, META[key][1] * sh - oy) if key in META else None
    return im, mp, wi

# ---------------- snow ----------------
_rng = np.random.default_rng(11)
NS = 150
SN_X = _rng.uniform(0, W, NS); SN_Y = _rng.uniform(-H, H, NS); SN_V = _rng.uniform(70, 230, NS)
SN_S = _rng.choice([0, 0, 0, 1, 1, 2], NS); SN_PH = _rng.uniform(0, 6.28, NS); SN_A = _rng.uniform(0.45, 0.95, NS)
def _flake(r, blur):
    s = int(r * 2 + blur * 4 + 4); im = Image.new("L", (s, s), 0)
    ImageDraw.Draw(im).ellipse([s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r], fill=255)
    return im.filter(ImageFilter.GaussianBlur(blur))
FLAKES = [_flake(3, 1), _flake(5, 1.5), _flake(9, 4)]
WHITE = Image.new("RGB", (40, 40), (255, 252, 246))
def snow(im, t, boost=1.0):
    for i in range(NS):
        v = SN_V[i] * (1 + 0.6 * SN_S[i]) * boost
        y = (SN_Y[i] + v * t) % (H + 60) - 30
        x = SN_X[i] + 26 * math.sin(t * 1.3 + SN_PH[i]) + 8 * t * (SN_S[i] - 1)
        f = FLAKES[SN_S[i]]
        a = f.point(lambda p, k=SN_A[i]: int(p * k))
        im.paste(WHITE.resize(f.size), (int(x - f.width / 2), int(y - f.height / 2)), a)

# ---------------- letter panel ----------------
PX0, PX1, PY0 = 80, 1000, 1120
LH = 88
PY1 = PY0 + 40 + LH * len(WISHES)
def panel(im, t):
    a = ease_out((t - T_PANEL) / 0.35) * (1 - ease_out((t - T_PULL) / 0.25))
    if a <= 0: return
    dy = 60 * (1 - ease_out((t - T_PANEL) / 0.35)) + 260 * ease_out((t - T_PULL) / 0.25)
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([PX0, PY0 + dy, PX1, PY1 + dy], radius=34, fill=(14, 9, 6, int(215 * a)),
                         outline=GOLD + (int(230 * a),), width=4)
    ld.line([(PX0 + 30, PY0 + dy + 14), (PX1 - 30, PY0 + dy + 14)], fill=RED + (int(200 * a),), width=4)
    im.paste(lay, (0, 0), lay)
    d = ImageDraw.Draw(im)
    for i, (_, text, _) in enumerate(WISHES):
        cy = PY0 + dy + 40 + LH * i + LH / 2 - 6
        tw = t - T_WISH[i]
        # empty box for every line, ticked when the wish lands
        bx = PX0 + 44
        box = [bx, cy - 24, bx + 48, cy + 24]
        d.rounded_rectangle(box, radius=9, outline=tuple(int(c * a) for c in GOLD), width=4)
        if tw > 0:
            ta = ease_out(tw / 0.18)
            p0, p1, p2 = (bx + 9, cy + 1), (bx + 20, cy + 14), (bx + 44, cy - 20)
            m = (p0[0] + (p1[0] - p0[0]) * min(1, ta * 2), p0[1] + (p1[1] - p0[1]) * min(1, ta * 2))
            d.line([p0, m], fill=(255, 214, 110), width=8)
            if ta > 0.5:
                q = (p1[0] + (p2[0] - p1[0]) * (ta - 0.5) * 2, p1[1] + (p2[1] - p1[1]) * (ta - 0.5) * 2)
                d.line([p1, q], fill=(255, 214, 110), width=8)
            mk = fit(text, SANS_B, 44, PX1 - PX0 - 140, 1)
            cur = tw < T_WISH[i + 1] - T_WISH[i]
            paste_text(im, mk, bx + 84 + mk.width / 2, cy + 2, alpha=a, reveal=ease_out(tw / 0.4),
                       color=None if cur else CREAM, shimmer=(tw - 0.2) / 0.9 if cur else None, glow=cur)
        else:
            d.line([(bx + 84, cy + 10), (PX1 - 60, cy + 10)], fill=tuple(int(c * a * 0.35) for c in CREAM), width=3)

def rings(im, pts, lt):
    if lt < 0.12: return
    d = ImageDraw.Draw(im)
    for p in pts:
        if p is None: continue
        r = 24 + 5 * math.sin(lt * 9)
        d.ellipse([p[0] - r - 4, p[1] - r - 4, p[0] + r + 4, p[1] + r + 4], outline=(10, 7, 4), width=11)
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], outline=GOLD, width=6)
        d.ellipse([p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6], fill=(255, 236, 180))

def header(im, t):
    a = 1 - ease_out((t - T_PULL) / 0.2)
    if a <= 0: return
    paste_text(im, text_mask("Dear Santa,", SCRIPT, 200), W / 2, 225, alpha=a, reveal=ease_out(t / 0.7),
               shimmer=(t - 0.8) / 1.4)
    paste_text(im, fit("ALL I WANT FOR CHRISTMAS IS...", SANS_B, 46, 900, 6), W / 2, 395,
               alpha=a * ease_out((t - 0.45) / 0.25), color=CREAM, glow=False)
    sub = t - (STARTS[0] + 2.2)                        # "...a back like this"
    if t < T_W0 and sub > 0:
        pill(im, "A BACK LIKE THIS", 500, ease_back(sub / 0.25), size=44)

def frame(fi):
    t = fi / FPS
    im, mp, wi = plate(t)
    im = Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * MUL, 0, 255).astype(np.uint8))
    header(im, t)
    if wi is not None:
        rings(im, [mp(k) for k in WISHES[wi][2]], t - T_WISH[wi])
    panel(im, t)
    if T_PULL <= t < T_NO:
        lt = t - T_PULL
        title(im, lt, "BUT MOSTLY...", "MY FIRST PULL-UP", y=250, bigsize=124)
        ft = t - T_TOP
        if 0 < ft < 0.1:
            im = Image.blend(im, Image.new("RGB", im.size, (255, 244, 214)), 0.45 * (1 - ft / 0.1))
    elif T_NO <= t < T_PLAN:
        lt = t - T_NO
        g = np.asarray(im).astype(np.float32); lum = g.mean(-1, keepdims=True)
        im = Image.fromarray(np.clip(lum * 0.55 + g * 0.2, 0, 255).astype(np.uint8))
        sc = ease_back(lt / 0.22)
        paste_text(im, text_mask("SANTA SAID", SANS_B, 84, 6), W / 2, 300, alpha=ease_out(lt / 0.15), color=(250, 244, 232), glow=False)
        paste_text(im, text_mask("NO.", SANS_B, 260, 10), W / 2, 470, scale=sc, color=RED, glow=False)
    elif t >= T_PLAN:
        lt = t - T_PLAN
        title(im, lt, "SO I MADE A", "30-DAY PULL-UP PLAN", y=250, bigsize=110)
        button(im, t - (STARTS[8] + 2.2), "LINK IN BIO", 500)
        sa = ease_back((t - T_SEND) / 0.3)
        if sa > 0:
            pill(im, "SEND THIS TO WHOEVER'S", 1380, sa, size=48, fill=GOLD, txt=(25, 18, 8))
            pill(im, "BUYING YOUR PRESENTS", 1490, sa, size=48, fill=GOLD, txt=(25, 18, 8))
    for s_ in CAPTIONED:
        caption(im, s_, t)
    if wi is not None:
        lt = t - T_WISH[wi]
        if lt < 0.07: im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.22 * (1 - lt / 0.07))
    if not (T_NO <= t < T_PLAN):
        snow(im, t, 1.0 if t < T_TOP else 1.6)
    return im

# ---------------- audio: trap 'Jingle Bells' (public-domain melody, 1857) ----------------
BPM = 128; SPB = 60 / BPM
NOTE = {"C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.0, "A4": 440.0, "C5": 523.25}
# (note, beats) for 8 bars
MEL = [("E4", 1), ("E4", 1), ("E4", 2), ("E4", 1), ("E4", 1), ("E4", 2), ("E4", 1), ("G4", 1), ("C4", 1.5), ("D4", 0.5), ("E4", 4),
       ("F4", 1), ("F4", 1), ("F4", 1.5), ("F4", 0.5), ("F4", 1), ("E4", 1), ("E4", 1), ("E4", 0.5), ("E4", 0.5),
       ("E4", 1), ("D4", 1), ("D4", 1), ("E4", 1), ("D4", 2), ("G4", 2)]
ROOTS = [65.41, 65.41, 65.41, 65.41, 87.31, 65.41, 98.0, 98.0]    # C C C C F C G G (bass, per bar)

def bell(f, d=0.9):
    tt = np.arange(int(d * SR)) / SR
    idx = 2.2 * np.exp(-tt * 9)
    y = np.sin(2 * np.pi * f * 2 * tt + idx * np.sin(2 * np.pi * f * 2 * 3.5 * tt)) * np.exp(-tt * 4.5)
    y += 0.35 * np.sin(2 * np.pi * f * 4 * tt) * np.exp(-tt * 9)
    return y * 0.20

def sleigh():
    n = int(0.09 * SR); rng = np.random.default_rng(int(1e6 * np.random.rand()) % 999)
    x = rng.standard_normal(n); x = np.diff(np.diff(x, prepend=0), prepend=0)
    env = np.zeros(n)
    for k in (0, 0.012, 0.026):
        i = int(k * SR); env[i:] += np.exp(-np.arange(n - i) / SR * 70)
    return x * env * 0.035

def music(total):
    n = int(total * SR); y = np.zeros(n)
    beats = int(total / SPB) + 1
    kick = sfx_hit(0.35) * 1.05; cl = clap()
    rng = np.random.default_rng(4)
    hat = rng.standard_normal(int(0.035 * SR)) * np.exp(-np.arange(int(0.035 * SR)) / SR * 120) * 0.13
    hat = hat - np.convolve(hat, np.ones(6) / 6, "same")
    def add(sig, t, g=1.0):
        i = int(t * SR)
        if 0 <= i < n: m = min(len(sig), n - i); y[i:i + m] += sig[:m] * g
    for b in range(beats):
        t = b * SPB; bar = (b // 4) % 8; inb = b % 4
        if inb in (0,) or (inb == 2 and bar % 2 == 1): add(kick, t)
        if inb == 2: add(kick, t + SPB * 0.75, 0.7)
        if inb in (1, 3): add(cl, t)
        for h in (0, 0.5): add(hat, t + h * SPB)
        if inb == 3 and bar % 2 == 1:
            for h in (0.25, 0.75): add(hat, t + h * SPB, 0.8)
        for h in (0, 0.5): add(sleigh(), t + h * SPB, 1.0 if h == 0 else 0.7)
        if inb == 0:                               # 808 bass per bar
            L_ = int(SPB * 4 * SR); tt = np.arange(L_) / SR; f = ROOTS[bar]
            sub = np.sin(2 * np.pi * f * tt + 0.8 * np.sin(2 * np.pi * f * tt)) * np.exp(-tt * 0.9) * 0.20
            add(sub, t)
    t = 0.0
    while t < total:
        for nm, d in MEL:
            add(bell(NOTE[nm]), t); add(bell(NOTE[nm] * 2, 0.5), t, 0.25); t += d * SPB
            if t >= total: break
    fade = np.ones(n); fl = int(0.6 * SR); fade[-fl:] = np.linspace(1, 0, fl)
    return y * fade

def scratch():
    n = int(0.45 * SR); tt = np.arange(n) / SR
    f = 900 * np.exp(-tt * 5) + 120
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR)
    noise = np.random.default_rng(2).standard_normal(n)
    return (0.5 * tone + 0.4 * noise) * np.exp(-tt * 6) * np.sin(np.pi * np.clip(tt / 0.45, 0, 1)) * 0.5

def ding():
    return bell(NOTE["C5"] * 2, 0.6) * 1.4

def mix():
    n = int(TOTAL * SR)
    vo = np.zeros(n)
    for st, c in zip(STARTS, clips):
        i = int(st * SR); vo[i:i + len(c)] += c[:n - i]
    a = music(T_NO + 0.1)[:int(T_NO * SR)]
    fo = int(0.04 * SR); a[-fo:] *= np.linspace(1, 0, fo)
    b = music(TOTAL - T_PLAN + 0.2)
    mus = np.zeros(n); mus[:len(a)] += a
    i = int(T_PLAN * SR); mus[i:] += b[:n - i]
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[j:j + hop] ** 2)) for j in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    duck = 1 - 0.55 * np.repeat(env, hop)[:n]
    out = vo * 1.1 + mus * 0.62 * duck
    cues = [(0.0, boom(), 0.5), (T_PANEL - 0.1, sfx_whoosh(), 0.2)]
    for k in range(len(WISHES)):
        cues += [(T_WISH[k], ding(), 0.6), (T_WISH[k], sfx_hit(), 0.25)]
    cues += [(T_PULL - 0.1, sfx_whoosh(), 0.3), (T_TOP, boom(), 0.75), (T_NO, scratch(), 0.8),
             (T_PLAN, boom(), 0.7), (T_SEND, sfx_whoosh(), 0.3)]
    for t, s_, g in cues:
        i = int(max(0, t) * SR); m = min(len(s_), n - i)
        if m > 0: out[i:i + m] += s_[:m] * g
    return out / max(1.0, np.abs(out).max() / 0.95)

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        frame(int(float(sys.argv[2]) * FPS)).save(sys.argv[3])
    elif mode == "audio":
        np.random.seed(1)
        sf.write("/home/claude/b3d/audios.wav", mix(), SR); print(TOTAL, NF)
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/spart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
