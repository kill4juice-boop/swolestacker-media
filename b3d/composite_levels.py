"""'How many pull-ups can you do?' rank Reel: rep counter climbs through levels, viewers comment their max."""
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
exec(_src[_src.index("def boom("):_src.index("def mix2(")], globals())

# ---------------- voiceover-driven timeline ----------------
SAY = ["How many pull-ups can you actually do? Be honest.", "Zero? Everyone starts here.",
       "One to four. Beginner. You've got your first rep.", "Five to nine. Intermediate. Now we're talking.",
       "Ten to fourteen. Advanced. Proper strong.", "Fifteen to nineteen. Athlete. Your lats are huge.",
       "Twenty plus? Elite. Respect.", "Comment your max. Save this, test again in 30 days, and follow to level up."]
clips = [sf.read(f"/home/claude/tts/lv_{i}.wav")[0] for i in range(len(SAY))]
DURS = [len(c) / SR for c in clips]
GAPS = [0.25, 0.2, 0.15, 0.15, 0.15, 0.15, 0.4, 0.0]
STARTS = []; _t = 0.1
for d_, g_ in zip(DURS, GAPS): STARTS.append(_t); _t += d_ + g_
TOTAL = STARTS[7] + DURS[7] + 0.7
NF = int(TOTAL * FPS)
CAPTIONED = (0, 1, 7)

TIERS = [("0", "STARTING LINE", (170, 170, 176)),
         ("1-4", "BEGINNER", (214, 140, 74)),
         ("5-9", "INTERMEDIATE", (206, 212, 224)),
         ("10-14", "ADVANCED", (240, 196, 92)),
         ("15-19", "ATHLETE", (110, 222, 236)),
         ("20+", "ELITE", (255, 84, 60))]
LO = [0, 1, 5, 10, 15, 20]
T_TIER = [STARTS[i + 1] - 0.05 for i in range(6)]       # tier i begins
T_OUT = STARTS[7] - 0.1
T_ELITE_FLASH = T_TIER[5] + 0.55

def tier_at(t):
    if t < T_TIER[0]: return None, t
    if t >= T_OUT: return 6, t - T_OUT
    for i in range(5, -1, -1):
        if t >= T_TIER[i]: return i, t - T_TIER[i]

# rep counter: piecewise-linear count, reps land on the chin-over-bar moment
KNOTS = [(0, 0.0), (T_TIER[1] + 0.15, 0.0), (T_TIER[2] - 0.3, 4.0), (T_TIER[2] + 0.1, 4.0), (T_TIER[3] - 0.3, 9.0),
         (T_TIER[3] + 0.1, 9.0), (T_TIER[4] - 0.3, 14.0), (T_TIER[4] + 0.1, 14.0), (T_TIER[5] - 0.25, 19.0),
         (T_TIER[5], 19.0), (T_ELITE_FLASH, 20.0), (T_OUT - 0.3, 26.0), (TOTAL + 1, 26.0)]
def count(t):
    for (t0, c0), (t1, c1) in zip(KNOTS, KNOTS[1:]):
        if t0 <= t < t1: return c0 + (c1 - c0) * (t - t0) / max(1e-6, t1 - t0)
    return KNOTS[-1][1]
def shown(t): return int(math.floor(count(t) + 0.5))
def rate(t, dt=0.1): return (count(t + dt) - count(t)) / dt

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

STROBE = ["lat", "delt", "traps", "lowtrap", "teres"]
PULL = [0] * 6 + list(range(25)) + [24] * 8 + list(range(24, -1, -1))
def shot(t):
    ti, lt = tier_at(t)
    if ti == 5 and t >= T_ELITE_FLASH:                  # elite: every muscle fires
        return f"{FR}/Q_{STROBE[int((t - T_ELITE_FLASH) / 0.16) % 5]}_8.jpg", 0.08 * (1 - ease_out((t - T_ELITE_FLASH) / 0.3))
    if ti == 6:                                         # outro: steady reps
        return f"{FR}/A_pull_{PULL[int(lt * FPS * 1.3) % len(PULL)]:02d}.jpg", 0.06 * (1 - ease_out(lt / 0.3))
    c = count(t)
    if c < 0.01:                                        # hanging, straining
        k = int(round(1.5 + 1.5 * math.sin(t * 7))) if t > 0.3 else 0
    else:
        f = c - math.floor(c)                           # 0 = bottom, 0.5 = chin over bar
        k = int(round(24 * (1 - abs(2 * f - 1))))
    punch = 0.0
    if ti is not None and ti > 0: punch = 0.06 * (1 - ease_out(lt / 0.25))
    if ti is None: punch = 0.10 * (1 - ease_out(t / 0.45))
    return f"{FR}/A_pull_{k:02d}.jpg", punch

def plate(t):
    path, punch = shot(t)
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
    return im

# ---------------- rank ladder ----------------
LX0, LX1, LY0, LH = 130, 950, 1150, 74
LY1 = LY0 + 24 + LH * 6
def ladder(im, t):
    a = ease_out((t - 0.7) / 0.35)
    if a <= 0: return
    dy = 70 * (1 - a)
    cur, _ = tier_at(t)
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([LX0, LY0 - 12 + dy, LX1, LY1 + dy], radius=30, fill=(12, 8, 6, int(205 * a)),
                         outline=GOLD + (int(200 * a),), width=3)
    for i, (rng, name, col) in enumerate(TIERS):
        y0 = LY0 + 6 + LH * i + dy
        active = cur == i or (cur == 6)
        if cur == i:
            pa = ease_out((t - T_TIER[i]) / 0.2)
            ld.rounded_rectangle([LX0 + 12, y0, LX1 - 12, y0 + LH - 8], radius=22, fill=col + (int(235 * a * pa),))
    if cur is not None and cur < 6:
        gl = lay.filter(ImageFilter.GaussianBlur(16)); im.paste(gl, (0, 0), gl)
    im.paste(lay, (0, 0), lay)
    d = ImageDraw.Draw(im)
    for i, (rng, name, col) in enumerate(TIERS):
        cy = LY0 + 6 + LH * i + dy + (LH - 8) / 2
        here = cur == i
        done = cur is not None and (cur == 6 or (cur > i))
        if here: rc, nc = (20, 14, 8), (20, 14, 8)
        elif done: rc, nc = col, CREAM
        else: rc, nc = tuple(int(c * 0.45) for c in col), (110, 104, 96)
        mr = text_mask(rng, SANS_B, 40, 2)
        paste_text(im, mr, LX0 + 40 + mr.width / 2, cy + 2, alpha=a, color=rc, glow=False)
        mn = fit(name, SANS_B, 42, 520, 3)
        paste_text(im, mn, LX0 + 230 + mn.width / 2, cy + 2, alpha=a, color=nc, glow=False)
        if done and cur != 6:
            x, y = LX1 - 70, cy
            d.line([(x - 14, y), (x - 4, y + 11), (x + 16, y - 13)], fill=col, width=7)

# ---------------- rep counter ----------------
BX0, BX1, BY0, BY1 = 806, 1036, 590, 800
def counter(im, t):
    a = ease_out((t - 0.25) / 0.3)
    if a <= 0: return
    ti, lt = tier_at(t)
    col = TIERS[ti][2] if ti is not None and ti < 6 else GOLD
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([BX0, BY0, BX1, BY1], radius=30, fill=(12, 8, 6, int(215 * a)), outline=col + (int(255 * a),), width=5)
    im.paste(lay, (0, 0), lay)
    paste_text(im, text_mask("REPS", SANS_B, 32, 6), (BX0 + BX1) / 2, BY0 + 40, alpha=a, color=CREAM, glow=False)
    if ti is None or ti == 6:
        txt, sc = "?", 1 + 0.06 * math.sin(t * 8)
    else:
        n = shown(t); txt = str(n)
        # pop on each new rep
        tp = t
        while tp > 0 and shown(tp - 1 / FPS) == n: tp -= 1 / FPS
        sc = 1 + 0.25 * (1 - ease_out((t - tp) / 0.12)) if n > 0 else 1
    m = fit(txt, SANS_B, 120, BX1 - BX0 - 30, 0)
    paste_text(im, m, (BX0 + BX1) / 2, BY0 + 128, scale=sc, alpha=a, color=col)
    r = rate(t)
    if ti is not None and ti < 6 and r > 1.2:
        paste_text(im, text_mask("x2 SPEED" if r < 3.0 else "x4 SPEED", SANS_B, 28, 4), (BX0 + BX1) / 2, BY1 + 36,
                   alpha=a * 0.9, color=CREAM, glow=False)

def frame(fi):
    t = fi / FPS
    im = plate(t)
    im = Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * MUL, 0, 255).astype(np.uint8))
    ti, lt = tier_at(t)
    if ti is None:
        title(im, t + 0.3, "HOW MANY PULL-UPS", "CAN YOU DO?", y=230, bigsize=140)
        bt = t - (STARTS[0] + 1.95)                     # "be honest"
        if bt > 0: pill(im, "BE HONEST", 470, ease_back(bt / 0.25), size=44)
    elif ti < 6:
        rng, name, col = TIERS[ti]
        paste_text(im, fit(rng + " REPS", SANS_B, 52, 900, 8), W / 2, 230,
                   alpha=ease_out(lt / 0.2), color=CREAM, glow=False)
        sz = 150 if ti == 5 else 120
        paste_text(im, fit(name, SANS_B, sz, 990, 6), W / 2, 345, scale=ease_back(lt / 0.3), color=col)
        if ti == 5:
            ft = t - T_ELITE_FLASH
            if 0 < ft < 0.12: im = Image.blend(im, Image.new("RGB", im.size, (255, 236, 200)), 0.55 * (1 - ft / 0.12))
    else:
        title(im, lt, "WHAT'S YOUR MAX?", "COMMENT IT", y=230, bigsize=140)
        button(im, lt - 1.9, "FOLLOW TO LEVEL UP", 500)
        pill(im, "SAVE IT. RETEST IN 30 DAYS.", 1000, ease_back((lt - 0.95) / 0.3), size=38)
    counter(im, t)
    ladder(im, t)
    for s_ in CAPTIONED:
        caption(im, s_, t)
    if ti is not None and ti < 6 and lt < 0.07:
        im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.2 * (1 - lt / 0.07))
    return im

# ---------------- audio ----------------
def blip(f):
    tt = np.arange(int(0.08 * SR)) / SR
    return (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * 55) * 0.35

def chime(f=1046.5):
    tt = np.arange(int(0.7 * SR)) / SR
    return sum(np.sin(2 * np.pi * f * m * tt) * np.exp(-tt * (5 + 3 * j)) * g
               for j, (m, g) in enumerate([(1, 0.3), (1.5, 0.18), (2, 0.12)]))

def mix():
    n = int(TOTAL * SR)
    vo = np.zeros(n)
    for st, c in zip(STARTS, clips):
        i = int(st * SR); vo[i:i + len(c)] += c[:n - i]
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[j:j + hop] ** 2)) for j in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    duck = 1 - 0.55 * np.repeat(env, hop)[:n]
    out = vo * 1.1 + beat2(TOTAL, bpm=118)[:n] * 0.5 * duck
    cues = [(0.0, boom(), 0.55), (0.65, sfx_whoosh(), 0.2)]
    for i in range(1, 6): cues += [(T_TIER[i] - 0.05, sfx_whoosh(), 0.25), (T_TIER[i], chime(880 * 1.122 ** i), 0.7)]
    cues += [(T_TIER[0], chime(784), 0.5), (T_ELITE_FLASH, boom(), 0.85), (T_OUT, boom(), 0.55)]
    prev = 0; tt = 0.0
    while tt < T_OUT:                                   # rising blip on every rep
        s = shown(tt)
        if s > prev: cues.append((tt, blip(700 + 45 * s), 0.55)); prev = s
        tt += 1 / FPS
    for t, s_, g in cues:
        i = int(max(0, t) * SR); m = min(len(s_), n - i)
        if m > 0: out[i:i + m] += s_[:m] * g
    return out / max(1.0, np.abs(out).max() / 0.95)

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        frame(int(float(sys.argv[2]) * FPS)).save(sys.argv[3])
    elif mode == "audio":
        sf.write("/home/claude/b3d/audiol.wav", mix(), SR); print(TOTAL, NF)
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/lpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
