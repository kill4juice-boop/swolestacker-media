import sys, os, json, math, subprocess, functools
import numpy as np
sys.path.insert(0, "/home/claude/reel")
from render import (text_mask, paste_text, ease_out, ease_back, clamp, SANS_B, SANS_M, SANS_L, SCRIPT, W, H, FPS)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import soundfile as sf
from talking import SR, sfx_whoosh, sfx_hit

HERE = os.path.dirname(os.path.abspath(__file__))
FR = "/home/claude/b3d/frames"
CREAM = (240, 222, 186); GOLD = (236, 188, 84)
_src = open(os.path.join(HERE, "composite3.py")).read()
exec(_src[_src.index("def fit("):_src.index("def frame(fi):")], globals())     # title, label, pill, caption, button...
exec(_src[_src.index("def boom("):_src.index("def mix2(")], globals())       # boom, clap, beat2

MUS = [("lat", "LATS", "They pull your arms down"),
       ("traps", "UPPER TRAPS", "They shrug your shoulders up"),
       ("delt", "REAR DELTS", "They pull your arms back"),
       ("lowtrap", "LOWER TRAPS", "They pull your shoulder blades down"),
       ("teres", "TERES MAJOR", "The lats' little helper"),
       ("infra", "INFRASPINATUS", "Part of your rotator cuff")]
SAY_ALL = ["Bet you can't name all six of these back muscles.",
           "Lats. They pull your arms down.", "Upper traps. They shrug your shoulders up.",
           "Rear delts. They pull your arms back.", "Lower traps. They pull your shoulder blades down.",
           "Teres major. The lats' little helper.", "Infraspinatus. Part of your rotator cuff.",
           "Comment your score out of six. And follow for the next quiz."]
clips = [sf.read(f"/home/claude/tts/q_{i}.wav")[0] for i in range(8)]
dur = [len(c) / SR for c in clips]

# ---------- timeline ----------
COUNT = 1.2
STARTS, DURS, SAY = [], [], []
def place(i, t): STARTS.append(t); DURS.append(dur[i]); SAY.append(SAY_ALL[i])
place(0, 0.15)
cur = 0.15 + dur[0] + 0.25
SEG = []                         # (q_start, reveal, end)
for i in range(6):
    q = cur; r = q + COUNT
    place(i + 1, r + 0.05)
    e = r + 0.05 + dur[i + 1] + 0.2
    SEG.append((q, r, e)); cur = e
OUT0 = cur
place(7, OUT0 + 0.1)
TOTAL = OUT0 + 0.1 + dur[7] + 0.9
NF = int(TOTAL * FPS)

META = json.load(open(f"{FR}/Q_meta.json"))
yy, xx = np.mgrid[0:H, 0:W]
VIG = np.clip(1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2), 0.35, 1)[..., None]
TOPG = np.clip(1 - yy / 700.0, 0, 1)[..., None] * 0.55
MUL = (VIG * (1 - TOPG)).astype(np.float32)

@functools.lru_cache(maxsize=64)
def load(name, k):
    im = Image.open(f"{FR}/Q_{name}_{k}.jpg").convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    return Image.fromarray(np.clip(a + g * np.array([255, 170, 40]) * 0.4, 0, 255).astype(np.uint8))

def which(t):
    """returns (plate name, plate frame k, segment index or None, phase, local time)"""
    if t < SEG[0][0]:
        nm = MUS[int(t / 0.32) % 6][0] if t > 0.25 else "lat"
        return nm, 8, None, "hook", t
    for i, (q, r, e) in enumerate(SEG):
        if q <= t < e:
            lt = t - q
            k = max(1, min(8, 1 + int(lt * FPS)))
            return MUS[i][0], k, i, ("ask" if t < r else "reveal"), lt
    lt = t - OUT0
    return MUS[int(lt / 0.5) % 6][0], 8, None, "outro", lt

def arrows(im, lt, pts):
    a = ease_out(lt / 0.3)
    pts = [p for p in pts if p is not None]
    if a <= 0 or not pts: return
    ax, ay = W / 2, min(1460, max(p[1] for p in pts) + 230)
    d = ImageDraw.Draw(im)
    for p in pts:
        _arrow(d, (ax, ay), p, a)
        if a > 0.95:
            rr = 20 + 4 * math.sin(lt * 9)
            d.ellipse([p[0] - rr - 4, p[1] - rr - 4, p[0] + rr + 4, p[1] + rr + 4], outline=(10, 7, 4), width=11)
            d.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], outline=GOLD, width=6)
            d.ellipse([p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6], fill=(255, 236, 180))
    d.ellipse([ax - 12, ay - 12, ax + 12, ay + 12], fill=GOLD, outline=(10, 7, 4), width=4)

def frame(fi):
    t = fi / FPS
    nm, k, seg, phase, lt = which(t)
    src = load(nm, k)
    z = (W / src.width) * (1.0 + 0.05 * t / TOTAL + (0.05 * (1 - ease_out((t - SEG[seg][1]) / 0.3)) if phase == "reveal" else 0)
                           + (0.12 * (1 - ease_out(t / 0.4)) if phase == "hook" else 0))
    sw, sh = int(src.width * z), int(src.height * z)
    big = src.resize((sw, sh), Image.LANCZOS) if abs(z - 1) > 1e-3 else src
    ox, oy = (sw - W) // 2, (sh - H) // 2
    im = big.crop((ox, oy, ox + W, oy + H))
    im = Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * MUL, 0, 255).astype(np.uint8))
    mp = lambda key: (META[key][0] * sw - ox, META[key][1] * sh - oy) if key in META else None
    if phase == "hook":
        title(im, t + 0.3, "BET YOU CAN'T", "NAME ALL 6", bigsize=150)
        pill(im, "3D BACK MUSCLE QUIZ", 470, ease_out(t / 0.3), size=38)
    elif phase in ("ask", "reveal"):
        key, name, what = MUS[seg]
        q, r, e = SEG[seg]
        if phase == "ask":
            title(im, lt, f"MUSCLE {seg + 1} OF 6", "NAME IT", bigsize=140)
            n = 3 - int(lt / (COUNT / 3))
            if n >= 1:
                ph = (lt % (COUNT / 3)) / (COUNT / 3)
                paste_text(im, text_mask(str(n), SANS_B, 260), W / 2, 1380, scale=1.25 - 0.25 * ease_out(ph / 0.4),
                           alpha=1 - max(0, ph - 0.75) * 4, shimmer=ph)
        else:
            rt = t - r
            title(im, rt + 0.05, f"MUSCLE {seg + 1} OF 6", name, bigsize=130)
            pill(im, what.upper(), 470, ease_out((rt - 0.25) / 0.3), size=34, txt=CREAM)
            arrows(im, rt - 0.15, [mp(key + "L"), mp(key + "R")])
            if rt < 0.08:
                im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.3 * (1 - rt / 0.08))
        # progress dots
        d = ImageDraw.Draw(im)
        for j in range(6):
            x = W / 2 + (j - 2.5) * 64; y = 572
            done = j < seg or (j == seg and phase == "reveal")
            d.ellipse([x - 19, y - 19, x + 19, y + 19], fill=(10, 7, 4))
            d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=GOLD if done else (40, 32, 24), outline=GOLD, width=4)
    else:
        title(im, lt + 0.1, "HOW MANY DID YOU GET?", "COMMENT /6", bigsize=150)
        button(im, lt - 0.5, "FOLLOW FOR THE NEXT QUIZ", 480)
        pill(im, "SEND THIS TO YOUR GYM BUDDY", 615, ease_out((lt - 1.0) / 0.4), size=34, txt=CREAM)
    for s in range(len(SAY)):
        caption(im, s, t)
    return im

def tick():
    tt = np.arange(int(0.07 * SR)) / SR
    return np.sin(2 * np.pi * 1900 * tt) * np.exp(-tt * 70) * 0.5

def mixq():
    n = int(TOTAL * SR); vo = np.zeros(n)
    for s, c in zip(STARTS, clips):
        i = int(s * SR); vo[i:i + len(c)] += c[:n - i]
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[i:i + hop] ** 2)) for i in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    out = vo * 1.05 + beat2(TOTAL)[:n] * 0.40 * (1 - 0.6 * np.repeat(env, hop)[:n])
    cues = [(0.0, boom(), 0.7)]
    for q, r, e in SEG:
        cues += [(q - 0.1, sfx_whoosh(), 0.3)] + [(q + j * COUNT / 3, tick(), 0.6) for j in range(3)] + [(r, sfx_hit(), 0.6)]
    cues += [(OUT0, boom(), 0.6)]
    for t, s_, g in cues:
        i = int(max(0, t) * SR); m = min(len(s_), n - i)
        if m > 0: out[i:i + m] += s_[:m] * g
    return out / max(1.0, np.abs(out).max() / 0.95)

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "still":
        frame(int(float(sys.argv[2]) * FPS)).save(sys.argv[3])
    elif mode == "audio":
        sf.write("/home/claude/b3d/audioq.wav", mixq(), SR); print(TOTAL, NF)
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/qpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
