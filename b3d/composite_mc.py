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
exec(_src[_src.index("def fit("):_src.index("def frame(fi):")], globals())
exec(_src[_src.index("def boom("):_src.index("def mix2(")], globals())
_q = open(os.path.join(HERE, "composite_quiz.py")).read()
exec(_q[_q.index("def arrows("):_q.index("def frame(fi):")], globals())
exec(_q[_q.index("def tick():"):_q.index("def mixq():")], globals())

ROUNDS = [("lat", ["TRAPS", "LATS", "OBLIQUES"], 1),
          ("traps", ["UPPER TRAPS", "RHOMBOIDS", "REAR DELTS"], 0),
          ("delt", ["ROTATOR CUFF", "BICEPS", "REAR DELTS"], 2),
          ("lowtrap", ["LATS", "LOWER TRAPS", "ERECTOR SPINAE"], 1),
          ("teres", ["TERES MAJOR", "TERES MINOR", "SERRATUS"], 0)]
SAY_ALL = ["Quiz number two. This one is harder. Can you get five out of five?",
           "B. Your lats.", "A. Your upper traps.", "C. Your rear delts.", "B. Your lower traps.", "A. Teres major.",
           "Comment your score. Quiz three is the hardest yet. Follow so you don't miss it."]
clips = [sf.read(f"/home/claude/tts/m_{i}.wav")[0] for i in range(7)]
dur = [len(c) / SR for c in clips]

COUNT = 1.8
STARTS, DURS, SAY = [], [], []
def place(i, t): STARTS.append(t); DURS.append(dur[i]); SAY.append(SAY_ALL[i])
place(0, 0.15)
cur = 0.15 + dur[0] + 0.2
SEG = []
for i in range(5):
    q = cur; r = q + COUNT
    place(i + 1, r + 0.05)
    e = r + 0.05 + dur[i + 1] + 0.45
    SEG.append((q, r, e)); cur = e
OUT0 = cur
place(6, OUT0 + 0.1)
TOTAL = OUT0 + 0.1 + dur[6] + 0.9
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

ORDER = ["lat", "traps", "delt", "lowtrap", "teres", "infra"]
def which(t):
    if t < SEG[0][0]:
        return (ORDER[int(t / 0.32) % 6] if t > 0.25 else "lat"), 8, None, "hook", t
    for i, (q, r, e) in enumerate(SEG):
        if q <= t < e:
            lt = t - q
            return ROUNDS[i][0], max(1, min(8, 1 + int(lt * FPS))), i, ("ask" if t < r else "reveal"), lt
    lt = t - OUT0
    return ORDER[int(lt / 0.5) % 6], 8, None, "outro", lt

def option(im, i, letter, text, a, state):
    """state: 0 neutral, 1 correct, 2 wrong"""
    if a <= 0: return
    cy = 1235 + i * 118; bw, bh = 760, 96; x0 = W / 2 - bw / 2
    dx = 80 * (1 - a)
    fill = (236, 188, 84) if state == 1 else (18, 13, 8)
    alpha = 0.4 if state == 2 else 1.0
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([x0 + dx, cy - bh / 2, x0 + bw + dx, cy + bh / 2], radius=bh // 2,
                         fill=fill + (int(235 * a * alpha),), outline=GOLD + (int(255 * a * alpha),), width=4)
    ld.ellipse([x0 + dx + 14, cy - 34, x0 + dx + 82, cy + 34], fill=((25, 18, 8) if state == 1 else GOLD) + (int(255 * a * alpha),))
    if state == 1:
        gl = lay.filter(ImageFilter.GaussianBlur(20)); im.paste(gl, (0, 0), gl)
    im.paste(lay, (0, 0), lay)
    paste_text(im, text_mask(letter, SANS_B, 44), x0 + dx + 48, cy + 2, alpha=a * alpha,
               color=(255, 214, 110) if state == 1 else (25, 18, 8), glow=False)
    m = text_mask(text, SANS_B, 46, 3)
    paste_text(im, m, x0 + dx + 112 + m.width / 2, cy + 2, alpha=a * alpha,
               color=(25, 18, 8) if state == 1 else CREAM, glow=False)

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
        title(im, t + 0.3, "HARDER THAN LAST TIME", "QUIZ #2", bigsize=170)
        pill(im, "CAN YOU GET 5/5?", 470, ease_out((t - 0.4) / 0.3), size=40)
    elif phase in ("ask", "reveal"):
        key, opts, ans = ROUNDS[seg]
        q, r, e = SEG[seg]
        title(im, lt, f"QUESTION {seg + 1} OF 5", "WHICH MUSCLE?", bigsize=120)
        for j, o in enumerate(opts):
            a = ease_out((lt - 0.1 - j * 0.15) / 0.3)
            st = 0 if phase == "ask" else (1 if j == ans else 2)
            option(im, j, "ABC"[j], o, a, st)
        if phase == "ask":
            n = 3 - int(lt / (COUNT / 3))
            if n >= 1:
                ph = (lt % (COUNT / 3)) / (COUNT / 3)
                paste_text(im, text_mask(str(n), SANS_B, 120), W - 120, 1000, scale=1.2 - 0.2 * ease_out(ph / 0.4),
                           alpha=1 - max(0, ph - 0.75) * 4, shimmer=ph)
        else:
            rt = t - r
            d = ImageDraw.Draw(im)
            if rt > 0.1:
                for p in (mp(key + "L"), mp(key + "R")):
                    if p is None: continue
                    rr = 22 + 4 * math.sin(rt * 9)
                    d.ellipse([p[0] - rr - 4, p[1] - rr - 4, p[0] + rr + 4, p[1] + rr + 4], outline=(10, 7, 4), width=11)
                    d.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], outline=GOLD, width=6)
            if rt < 0.08:
                im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.3 * (1 - rt / 0.08))
        d = ImageDraw.Draw(im)
        for j in range(5):
            x = W / 2 + (j - 2) * 64; y = 470
            done = j < seg or (j == seg and phase == "reveal")
            d.ellipse([x - 19, y - 19, x + 19, y + 19], fill=(10, 7, 4))
            d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=GOLD if done else (40, 32, 24), outline=GOLD, width=4)
    else:
        title(im, lt + 0.1, "COMMENT YOUR SCORE /5", "FOLLOW", bigsize=170)
        button(im, lt - 0.5, "QUIZ #3: THE HARDEST ONE", 480)
        pill(im, "SEND THIS TO YOUR GYM BUDDY", 615, ease_out((lt - 1.0) / 0.4), size=34, txt=CREAM)
    for s in range(len(SAY)):
        caption(im, s, t)
    return im

def mixm():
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
        sf.write("/home/claude/b3d/audiom.wav", mixm(), SR); print(TOTAL, NF)
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/mpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
