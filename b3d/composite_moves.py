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
exec(_src[_src.index("def boom("):_src.index("def cues():")], globals())

SAY = ["Can't do a pull-up yet? Do these three moves first.",
       "One. Scap pulls. They wake up your lower traps.",
       "Two. Slow negatives. Lower for five seconds. This builds your lats.",
       "Three. Top holds. Keep your chin over the bar. Your lats and teres major lock you in.",
       "Save this, and follow. The full 30-day plan is in my bio."]
clips = [sf.read(f"/home/claude/tts/v3m_{i}.wav")[0] for i in range(5)]
DURS = [len(c) / SR for c in clips]
STARTS = []; cur = 0.15
for d_ in DURS: STARTS.append(cur); cur += d_ + 0.3
TOTAL = cur + 0.6
NF = int(TOTAL * FPS)
SEC = [0.0] + [s - 0.12 for s in STARTS[1:]] + [TOTAL]

PULL = [0] * 4 + list(range(25)) + [24] * 8 + list(range(24, -1, -1)) + [0] * 4
SCAP = [0] * 4 + list(range(17)) + [16] * 10 + list(range(16, -1, -1)) + [0] * 4
# shots: (section, start fraction, cam, mode, frame function of local time)
NEG = lambda lt: max(8, 24 - int(lt * 6))                 # slow lowering, 24 -> 8
SHOTS = [(0, 0.0, "A", "pull", lambda lt: PULL[int(lt * FPS) % len(PULL)]),
         (0, 0.55, "C", "pull", lambda lt: PULL[(int(lt * FPS) + 20) % len(PULL)]),
         (1, 0.0, "C", "scap", lambda lt: SCAP[int(lt * FPS) % len(SCAP)]),
         (2, 0.0, "A", "pull", NEG),
         (2, 0.45, "C", "pull", NEG),
         (3, 0.0, "A", "pull", lambda lt: 24),
         (3, 0.35, "C", "pull", lambda lt: 24),
         (4, 0.0, "A", "pull", lambda lt: PULL[int(lt * FPS) % len(PULL)])]
SHOT_T = [SEC[s] + f * (SEC[s + 1] - SEC[s]) for s, f, *_ in SHOTS] + [TOTAL]

META = {}
for cam in "AC":
    for mode in ("pull", "scap"):
        p = f"{FR}/{cam}_{mode}_meta_0.json"
        if os.path.exists(p): META[(cam, mode)] = {int(k): v for k, v in json.load(open(p)).items()}
yy, xx = np.mgrid[0:H, 0:W]
VIG = np.clip(1 - 0.55 * (((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2), 0.35, 1)[..., None]
TOPG = np.clip(1 - yy / 700.0, 0, 1)[..., None] * 0.55
MUL = (VIG * (1 - TOPG)).astype(np.float32)

@functools.lru_cache(maxsize=128)
def load_frame(cam, mode, k):
    im = Image.open(f"{FR}/{cam}_{mode}_{k:02d}.jpg").convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    return Image.fromarray(np.clip(a + g * np.array([255, 170, 40]) * 0.4, 0, 255).astype(np.uint8))

def plate(t):
    i = 0
    for j in range(len(SHOTS)):
        if t >= SHOT_T[j]: i = j
    sec, _, cam, mode, ff = SHOTS[i]
    st = SHOT_T[i]; dt = t - st; dur = SHOT_T[i + 1] - st
    k = ff(dt)
    src = load_frame(cam, mode, k)
    punch = 0.18 if i == 0 else 0.07
    z = (W / src.width) * (1.0 + 0.05 * (dt / dur) + punch * (1 - ease_out(dt / (0.4 if i == 0 else 0.25))))
    sw, sh = int(src.width * z), int(src.height * z)
    big = src.resize((sw, sh), Image.LANCZOS) if abs(z - 1) > 1e-3 else src
    ox, oy = (sw - W) // 2, (sh - H) // 2
    im = big.crop((ox, oy, ox + W, oy + H))
    if src.width < W: im = im.filter(ImageFilter.UnsharpMask(2, 60, 2))
    meta = META.get((cam, mode), {}).get(k, {}) if cam == "C" else {}
    def mp(key):
        if key not in meta: return None
        x, y = meta[key]; return (x * sw - ox, y * sh - oy)
    return im, mp, sec, i

def frame(fi):
    t = fi / FPS
    im, mp, sec, shot = plate(t)
    im = Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * MUL, 0, 255).astype(np.uint8))
    lt = t - SEC[sec]
    if sec == 0:
        title(im, lt + 0.3, "CAN'T DO A PULL-UP?", "DO THESE 3", bigsize=150)
    elif sec == 1:
        title(im, lt, "MOVE 1", "SCAP PULLS", bigsize=140)
        pill(im, "3 SETS × 8 REPS", 470, ease_out((lt - 0.3) / 0.3), size=40)
        tl = t - (STARTS[1] + 1.6)
        if tl > 0: label(im, tl, "LOWER TRAPS", [mp("trapL"), mp("trapR")], "both")
    elif sec == 2:
        title(im, lt, "MOVE 2", "SLOW NEGATIVES", bigsize=120)
        pill(im, "3 × 3 REPS · 5 SEC DOWN", 470, ease_out((lt - 0.3) / 0.3), size=40)
        tl = t - (STARTS[2] + 2.9)
        if tl > 0: label(im, tl, "LATS", [mp("latL"), mp("latR")], "both")
    elif sec == 3:
        title(im, lt, "MOVE 3", "TOP HOLDS", bigsize=140)
        pill(im, "3 × 15 SECONDS", 470, ease_out((lt - 0.3) / 0.3), size=40)
        tl = t - (STARTS[3] + 3.0)
        if tl > 0:
            label(im, tl, "LATS", [mp("latL"), mp("latR")], "left")
            label(im, tl - 0.35, "TERES MAJOR", [mp("teresL"), mp("teresR")], "right")
    else:
        title(im, lt, None, "SAVE THIS", y=270, bigsize=150)
        button(im, lt - 0.4, "FOLLOW FOR MORE", 470)
        pill(im, "FULL 30-DAY PLAN: LINK IN BIO", 605, ease_out((lt - 1.0) / 0.4), size=34, txt=CREAM)
    for s in range(len(SAY)):
        caption(im, s, t)
    if 0 < lt < 0.08 and sec > 0:
        im = Image.blend(im, Image.new("RGB", im.size, (255, 240, 210)), 0.25 * (1 - lt / 0.08))
    return im

def cues():
    c = [(0.0, "b")]
    for j in range(1, len(SHOTS)): c.append((SHOT_T[j] - 0.12, "w"))
    for s in range(1, len(SAY)): c.append((SEC[s] + 0.02, "h"))
    return c

if __name__ == "__main__":
    mode = sys.argv[1]
    vo = np.zeros(int(TOTAL * SR))
    for s, c in zip(STARTS, clips):
        i = int(s * SR); vo[i:i + len(c)] += c[:len(vo) - i]
    if mode == "still":
        frame(int(float(sys.argv[2]) * FPS)).save(sys.argv[3])
    elif mode == "audio":
        sf.write("/home/claude/b3d/audiov.wav", mix2(vo, TOTAL, cues()), SR); print(TOTAL, NF)
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/vpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
