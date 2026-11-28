"""'Muscle Group Chat' Reel: the back muscles text each other on pull-up day; each one lights up when it talks."""
import sys, os, json, math, subprocess, functools
import numpy as np
sys.path.insert(0, "/home/claude/reel")
from render import (text_mask, paste_text, ease_out, ease_back, clamp, SANS_B, SANS_M, SANS_L, SCRIPT, W, H, FPS)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import soundfile as sf
from talking import SR, sfx_whoosh, sfx_hit

HERE = os.path.dirname(os.path.abspath(__file__))
FR = "/home/claude/b3d/frames"
CREAM = (240, 222, 186); GOLD = (236, 188, 84); INK = (25, 18, 8)
_src = open(os.path.join(HERE, "composite3.py")).read()
exec(_src[_src.index("def fit("):_src.index("def frame(fi):")], globals())
exec(_src[_src.index("def boom("):_src.index("def beat2(")], globals())

# ---------------- cast + script ----------------
CAST = {
    "brain": dict(name="BRAIN", col=(236, 188, 84), ini="B", side="R"),
    "traps": dict(name="UPPER TRAPS", col=(255, 112, 72), ini="UT", side="L", q="traps", pts=("trapallL", "trapallR")),
    "lats": dict(name="LATS", col=(104, 176, 255), ini="L", side="L", q="lat", pts=("latL", "latR")),
    "low": dict(name="LOWER TRAPS", col=(188, 144, 255), ini="LT", side="L", q="lowtrap", pts=("lowtrapL", "lowtrapR")),
    "teres": dict(name="TERES MAJOR", col=(88, 222, 198), ini="TM", side="L", q="teres", pts=("teresL", "teresR")),
    "grip": dict(name="GRIP", col=(216, 216, 222), ini="G", side="L"),
}
# (who, text on screen, text spoken, voice, speed, pitch shift in semitones, pause before)
LINES = [
    ("brain", "Pull-up day. Lock in.", "Pull-up day. Lock in.", "bm_george", 1.15, 0, 0.25),
    ("traps", "I GOT THIS!", "I got this!", "am_puck", 1.2, 2, 0.12),
    ("brain", "Traps. We talked about this.", "Traps. We talked about this.", "bm_george", 1.15, 0, 0.15),
    ("lats", "five more minutes...", "Five more minutes.", "am_onyx", 0.9, -3, 0.9),
    ("low", "I've never been used.\nNot once.", "I've never been used. Not once.", "af_nicole", 1.25, 0, 0.15),
    ("teres", "hi. does anyone know my name?", "Hi. Does anyone know my name?", "bf_emma", 1.1, 5, 0.12),
    ("grip", "guys... I'm slipping", "Guys. I'm slipping.", "am_fenrir", 1.1, 0, 0.18),
    ("brain", "HOLD ON!", "Hold on!", "bm_george", 1.25, 0, 0.08),
    ("brain", None, "Which muscle are you? Comment it.", "bm_george", 1.15, 0, 0.0),
]

def make_voices():
    """one voice per muscle; pitch shifted by resampling, trimmed, and levelled so they sit together"""
    from kokoro_onnx import Kokoro
    k = Kokoro("/home/claude/tts/kokoro.onnx", "/home/claude/tts/voices.bin")
    for i, (who, _, say, voice, speed, semi, _) in enumerate(LINES):
        r = 2 ** (semi / 12)
        s, sr = k.create(say, voice=voice, speed=speed / r, lang="en-gb" if voice[0] == "b" else "en-us")
        s = np.asarray(s, dtype=np.float64)
        if semi: s = np.interp(np.linspace(0, len(s) - 1, int(len(s) / r)), np.arange(len(s)), s)
        idx = np.where(np.abs(s) > 0.012)[0]
        s = s[max(0, idx[0] - int(0.03 * sr)):idx[-1] + int(0.06 * sr)]
        s = np.clip(s / (np.sqrt(np.mean(s[np.abs(s) > 0.02] ** 2)) + 1e-9) * 0.11, -0.95, 0.95)
        sf.write(f"/home/claude/tts/gc_{i}.wav", s, sr); print(i, who, voice, round(len(s) / sr, 2), flush=True)

if __name__ == "__main__" and sys.argv[1] == "tts":
    make_voices(); sys.exit(0)

clips = [sf.read(f"/home/claude/tts/gc_{i}.wav")[0] for i in range(len(LINES))]
DUR = [len(c) / SR for c in clips]
T = []; _c = 0.0
for i, ln in enumerate(LINES[:-1]):
    _c += ln[6]; T.append(_c); _c += DUR[i]
T_TYPE = T[3] - 0.8                               # "LATS is typing" appears
T_WIDE = T[6] - 0.06                              # cut to the wide shot for GRIP
T_LEFT = T[7] + DUR[7] + 0.3                      # "Grip left the chat": the hands let go
T_THUD = T_LEFT + 0.58
T_END = T_THUD + 0.8                              # end card
T.append(T_END + 0.2)
TOTAL = max(T_END + 2.7, T[-1] + DUR[-1] + 0.5)
NF = int(round(TOTAL * FPS))
MSGS = [dict(who=LINES[i][0], text=LINES[i][1], t=T[i], from_h=0) for i in range(8)]
MSGS.append(dict(kind="sys", text="Grip left the chat", t=T_LEFT, from_h=0, hot=True))
MSGS.append(dict(kind="sys", text="Brain added 5 muscles to the group", t=0.0, from_h=0))
MSGS.sort(key=lambda m: m["t"])
SPEAK = [(T[i], LINES[i][0]) for i in range(8)]   # who has the floor from when

# ---------------- 3D tile ----------------
META = json.load(open(f"{FR}/Q_meta.json"))
HANDS = [(292, 575), (748, 605)]
TX0, TY0, TW, TH = 60, 452, 960, 620
RW, RH = 1080.0, TH * 1080.0 / TW                 # source region at zoom 1
TMASK = Image.new("L", (TW, TH), 0); ImageDraw.Draw(TMASK).rounded_rectangle([0, 0, TW - 1, TH - 1], radius=40, fill=255)
_ty, _tx = np.mgrid[0:TH, 0:TW]
VIGT = np.clip(1 - 0.5 * (((_tx - TW / 2) / (TW * 0.72)) ** 2 + ((_ty - TH / 2) / (TH * 0.75)) ** 2), 0.4, 1)[..., None].astype(np.float32)

@functools.lru_cache(maxsize=48)
def load(path):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32); h_, w_ = a.shape[:2]
    hot = np.clip(np.minimum(a[..., 0], a[..., 1]) - 1.2 * a[..., 2] - 40, 0, 255)
    g = Image.fromarray(hot.astype(np.uint8)).resize((w_ // 4, h_ // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(9 * w_ / 720))
    g = np.asarray(g.resize((w_, h_), Image.BILINEAR)).astype(np.float32)[..., None] / 255.0
    return Image.fromarray(np.clip(a + g * np.array([255, 170, 40]) * 0.4, 0, 255).astype(np.uint8))

def qframe(who, k): return f"{FR}/Q_idle_0.jpg" if (who is None or k < 1) else f"{FR}/Q_{CAST[who]['q']}_{min(8, int(k))}.jpg"
ROLL = ["lats", "traps", "low", "teres"]

def scene(t):
    """-> (frame path, crop centre y, speaker shown in the tile, ring points in source px, seconds since this shot began, shake)"""
    def mus(who, k, since): return qframe(who, k), 800, who, [(META[p][0] * 1080, META[p][1] * 1920) for p in CAST[who]["pts"]], since, 0.0
    if t >= T_END:                                 # end card: which one are you?
        lt = t - T_END; i = int(lt / 0.42); who = ROLL[i % 4]
        return mus(who, 1 + (lt - i * 0.42) * 40, lt - i * 0.42)
    if t >= T_LEFT:                                # the fall
        k = min(19, 2 + int((t - T_LEFT) * 30))
        return f"{FR}/A_fall_{k:02d}.jpg", 828, None, [], t - T_WIDE, (10.0 * max(0, 1 - (t - T_THUD) / 0.3) if t >= T_THUD else 0.0)
    if t >= T_WIDE:                                # grip is going
        prog = (t - T_WIDE) / (T_LEFT - T_WIDE)
        k = 2 if (int(t * 15) % 2 and prog > 0.35) else 0
        return f"{FR}/A_fall_{k:02d}.jpg", 828, "grip", HANDS, t - T_WIDE, 2.0 + 5.0 * prog
    if t < T[1] - 0.05:                            # roll call while BRAIN opens
        i = int(t / 0.34); who = ROLL[i % 4]
        return mus(who, 4 + (t - i * 0.34) * 40, t - i * 0.34)
    who, since = None, 0.0
    for ts, w in SPEAK:
        if t >= ts: who, since = w, t - ts
    if who == "brain":                             # told off: traps power down, then lats stir while typing
        if t < T_TYPE:
            k = 8 - int(since * 14)
            if k >= 1: return qframe("traps", k), 800, None, [], 9.0, 0.0
            return qframe(None, 0), 800, None, [], 9.0, 0.0
        return qframe("lats", 1.5 + 1.2 * math.sin((t - T_TYPE) * 6)), 800, None, [], 9.0, 0.0
    if who == "lats": return mus(who, 1 + since / DUR[3] * 6.5, since)       # slow to wake
    if who == "traps":                                                         # over-eager: shakes with effort
        p, cy, w, pts, sn, _ = mus(who, 1 + since * 30, since); return p, cy, w, pts, sn, 5.0 * max(0.0, 1 - since / 0.6)
    return mus(who, 1 + since * 30, since)

def tile(t):
    path, cy, who, pts, since, shake = scene(t)
    src = load(path)
    zoom = 1.0 + 0.02 * math.sin(t * 0.7) + 0.02 + 0.05 * (1 - ease_out(since / 0.25))
    dx = shake * math.sin(t * 71); dy = shake * math.cos(t * 83)
    rw, rh = RW / zoom, RH / zoom
    x0 = min(max(0.0, (src.width - rw) / 2 + dx), src.width - rw); y0 = min(max(0.0, cy - rh / 2 + dy), src.height - rh)
    im = src.resize((TW, TH), Image.BICUBIC, box=(x0, y0, x0 + rw, y0 + rh))
    im = Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * VIGT, 0, 255).astype(np.uint8))
    s = TW / rw
    return im, who, [((px - x0) * s, (py - y0) * s) for px, py in pts], since

def rings(d, pts, since, col):
    if since < 0.1: return
    for x, y in pts:
        r = 21 + 4 * math.sin(since * 9)
        d.ellipse([x - r - 4, y - r - 4, x + r + 4, y + r + 4], outline=(10, 7, 4), width=10)
        d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=6)
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 240, 200))

F_TAG = ImageFont.truetype(SANS_B, 30)
def name_tag(d, who, t, ask=False):
    """video-call style 'who is talking' tag, bottom-left of the tile"""
    c = CAST[who]; txt = c["name"] + ("?" if ask else ""); tw = F_TAG.getlength(txt)
    x0, y0 = 22, 20; w = 30 + 20 + tw + (0 if ask else 64) + 22
    d.rounded_rectangle([x0, y0, x0 + w, y0 + 54], radius=27, fill=(14, 10, 8), outline=c["col"], width=3)
    d.ellipse([x0 + 18, y0 + 17, x0 + 38, y0 + 37], fill=c["col"])
    d.text((x0 + 50, y0 + 8), txt, font=F_TAG, fill=(250, 244, 232))
    if not ask:
        for j in range(3):                         # little sound bars
            hgt = 8 + 16 * abs(math.sin(t * 11 + j * 1.3)); bx = x0 + 50 + tw + 16 + j * 14
            d.rounded_rectangle([bx, y0 + 27 - hgt / 2, bx + 8, y0 + 27 + hgt / 2], radius=4, fill=c["col"])

# ---------------- headline ----------------
def shadow(im, mask, cx, cy, scale=1.0, a=0.6, blur=16, dy=6):
    if a <= 0 or scale <= 0.01: return
    if scale != 1.0: mask = mask.resize((max(1, int(mask.width * scale)), max(1, int(mask.height * scale))), Image.BILINEAR)
    pad = 50
    gm = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0); gm.paste(mask, (pad, pad))
    gm = gm.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(min(255, v * 1.6) * a))
    im.paste(Image.new("RGB", gm.size, (0, 0, 0)), (int(cx - mask.width / 2) - pad, int(cy - mask.height / 2) - pad + dy), gm)

def big(im, mask, cx, cy, scale=1.0, alpha=1.0, **kw):
    shadow(im, mask, cx, cy, scale, 0.6 * alpha)
    paste_text(im, mask, cx, cy, scale=scale, alpha=alpha, **kw)

def header(im, t):
    end = t >= T_END; lt = t - T_END if end else t
    m = fit("BE HONEST" if end else "POV: PULL-UP DAY", SANS_B, 42, 900, 8)
    paste_text(im, m, W / 2, 298, alpha=ease_out((lt + 0.1) / 0.2), color=CREAM, glow=False)
    big(im, fit("WHICH MUSCLE ARE YOU?" if end else "MUSCLE GROUP CHAT", SANS_B, 100, 950, 4), W / 2, 380,
        scale=ease_back((lt + 0.12) / 0.28), shimmer=(lt - 0.3) / 1.2)

# ---------------- chat ----------------
F_MSG = ImageFont.truetype(SANS_M, 50); F_NAME = ImageFont.truetype(SANS_B, 30)
F_INI = ImageFont.truetype(SANS_B, 24); F_SYS = ImageFont.truetype(SANS_M, 30); F_HOT = ImageFont.truetype(SANS_B, 38)
CH_X0, CH_W, CH_BOTTOM, CH_TOP, GAP, LH = 60, 860, 1520, 1084, 16, 62

def wrap(text, font, maxw):
    """greedy wrap, then narrow the box as far as the line count allows so the lines come out even"""
    def greedy(mw):
        lines = []; cur = ""
        for w in text.split():
            t2 = (cur + " " + w).strip()
            if font.getlength(t2) <= mw or not cur: cur = t2
            else: lines.append(cur); cur = w
        return lines + ([cur] if cur else [])
    best = greedy(maxw)
    if len(best) > 1:
        for mw in np.linspace(maxw, max(font.getlength(w) for w in text.split()), 30):
            l2 = greedy(mw)
            if len(l2) != len(best): break
            best = l2
    return best

def avatar(d, c, h):
    d.ellipse([0, h - 64, 64, h], fill=c["col"] + (255,))
    iw = F_INI.getlength(c["ini"]); d.text((32 - iw / 2, h - 32 - 17), c["ini"], font=F_INI, fill=INK)

@functools.lru_cache(maxsize=None)
def block(i):
    """one chat message as an RGBA strip (CH_W wide)"""
    m = MSGS[i]
    if m.get("kind") == "sys":
        hot = m.get("hot"); f = F_HOT if hot else F_SYS
        tw = f.getlength(m["text"]); h = 76 if hot else 60; cx = 420
        im = Image.new("RGBA", (CH_W, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        if hot:
            d.rounded_rectangle([cx - tw / 2 - 34, 4, cx + tw / 2 + 34, h - 4], radius=34, fill=(70, 24, 20, 248), outline=(255, 104, 80, 255), width=3)
            d.text((cx - tw / 2, 14), m["text"], font=f, fill=(255, 236, 224))
        else:
            d.rounded_rectangle([cx - tw / 2 - 28, 5, cx + tw / 2 + 28, h - 5], radius=25, fill=(46, 40, 36, 240))
            d.text((cx - tw / 2, 11), m["text"], font=f, fill=(204, 194, 180))
        return im
    c = CAST[m["who"]]; lines = m["text"].split("\n") if "\n" in m["text"] else wrap(m["text"], F_MSG, 640)
    bw = int(max(F_MSG.getlength(l) for l in lines) + 56); bh = len(lines) * LH + 34; h = 40 + bh
    im = Image.new("RGBA", (CH_W, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if c["side"] == "L":
        bx = 80; avatar(d, c, h)
        d.text((bx + 6, 0), c["name"], font=F_NAME, fill=c["col"])
        d.rounded_rectangle([bx, 40, bx + bw, h - 1], radius=34, fill=(28, 24, 22, 244), outline=c["col"] + (235,), width=3)
        col = (250, 244, 232)
    else:
        bx = 840 - bw; nw = F_NAME.getlength(c["name"])
        d.text((840 - nw - 6, 0), c["name"], font=F_NAME, fill=c["col"])
        d.rounded_rectangle([bx, 40, 840, h - 1], radius=34, fill=c["col"] + (255,))
        col = INK
    for j, l in enumerate(lines): d.text((bx + 28, 40 + 11 + j * LH), l, font=F_MSG, fill=col)
    return im

TYP_H = 40 + 68
def typing_block(who, t):
    c = CAST[who]; h = TYP_H
    im = Image.new("RGBA", (CH_W, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    avatar(d, c, h)
    d.text((86, 0), c["name"] + " is typing", font=F_NAME, fill=c["col"])
    d.rounded_rectangle([80, 40, 80 + 132, h - 1], radius=34, fill=(28, 24, 22, 244), outline=c["col"] + (235,), width=3)
    for j in range(3):
        yo = -8 * max(0.0, math.sin(t * 8 - j * 0.9))
        d.ellipse([80 + 33 + j * 27, 40 + 27 + yo, 80 + 48 + j * 27, 40 + 42 + yo], fill=(232, 226, 216, 255))
    return im

def paste_a(im, blk, y, a):
    if a <= 0.01 or y > H: return
    al = blk.getchannel("A")
    if a < 0.999: al = al.point(lambda v: int(v * a))
    im.paste(blk, (CH_X0, int(y)), al)

LATS_I = next(i for i, m in enumerate(MSGS) if m.get("who") == "lats")
def chat(im, t, a_all):
    if a_all <= 0: return
    live = [i for i, m in enumerate(MSGS) if m["t"] <= t]
    cur = float(CH_BOTTOM)
    if T_TYPE <= t < MSGS[LATS_I]["t"]:                       # typing indicator sits at the bottom
        p = ease_out((t - T_TYPE) / 0.18)
        paste_a(im, typing_block("lats", t), cur - TYP_H + (1 - p) * 26, p * a_all)
        cur -= (TYP_H + GAP) * p
    for n, i in enumerate(reversed(live)):
        blk = block(i); h = blk.height
        if n == 0 and not (T_TYPE <= t < MSGS[LATS_I]["t"]):
            p = ease_out((t - MSGS[i]["t"]) / 0.18)
            if i == LATS_I:                                   # grows out of the typing bubble
                eff = TYP_H + (h - TYP_H) * p
                paste_a(im, blk, cur - eff, a_all); cur -= eff + GAP
            else:
                paste_a(im, blk, cur - h + (1 - p) * 26, p * a_all); cur -= (h + GAP) * p
        else:
            y = cur - h
            paste_a(im, blk, y, a_all * clamp((y - (CH_TOP - 8)) / 20)); cur -= h + GAP
        if cur < CH_TOP: break

# ---------------- frame ----------------
_yy, _xx = np.mgrid[0:H, 0:W]
_g = (1 - np.clip(np.hypot((_xx - W / 2) / (W * 0.95), (_yy - 760) / (H * 0.62)), 0, 1))[..., None] ** 1.4
BG = Image.fromarray((np.array([7, 5, 4]) + (np.array([40, 28, 18]) - np.array([7, 5, 4])) * _g).astype(np.uint8))

F_BOX = ImageFont.truetype(SANS_M, 34)
def message_box(im, a):
    if a <= 0: return
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.rounded_rectangle([60, 1552, 820, 1636], radius=42, fill=(26, 22, 20, int(235 * a)), outline=(92, 78, 58, int(255 * a)), width=3)
    d.text((98, 1572), "Message the group...", font=F_BOX, fill=(138, 128, 114, int(255 * a)))
    d.ellipse([840, 1552, 924, 1636], fill=GOLD + (int(255 * a),))
    d.polygon([(866, 1574), (904, 1594), (866, 1614), (874, 1594)], fill=INK + (int(255 * a),))
    im.paste(lay, (0, 0), lay)

def frame(fi):
    t = fi / FPS
    im = BG.copy()
    tl, who, pts, since = tile(t)
    td = ImageDraw.Draw(tl)
    end = t >= T_END
    if who:
        rings(td, pts, since, CAST[who]["col"] if who == "grip" else GOLD)
        name_tag(td, who, t, ask=end)
    if T_THUD + 0.1 <= t < T_END:
        paste_text(tl, text_mask("ow.", SANS_M, 58), TW / 2, TH - 70, alpha=ease_out((t - T_THUD - 0.1) / 0.15), color=CREAM, glow=False)
    im.paste(tl, (TX0, TY0), TMASK)
    ImageDraw.Draw(im).rounded_rectangle([TX0 - 2, TY0 - 2, TX0 + TW + 1, TY0 + TH + 1], radius=42, outline=GOLD, width=4)
    header(im, t)
    a_chat = 1 - ease_out((t - (T_END - 0.12)) / 0.15)
    chat(im, t, a_chat); message_box(im, a_chat)
    if end:
        lt = t - T_END
        button(im, lt - 0.45, "COMMENT YOUR MUSCLE", 1200)
        pill(im, "FOLLOW FOR EPISODE 2", 1335, min(1.0, ease_back((lt - 1.1) / 0.3)), plus=True, size=44)
        pill(im, "SEND TO YOUR GYM BUDDY", 1440, ease_out((lt - 1.6) / 0.35), size=34, txt=CREAM)
        if lt < 0.1: im = Image.blend(im, Image.new("RGB", im.size, (255, 244, 214)), 0.3 * (1 - lt / 0.1))
    return im

# ---------------- audio ----------------
def pop(up=True):
    n = int(0.16 * SR); tt = np.arange(n) / SR; y = np.zeros(n)
    f1, f2 = (640, 960) if up else (540, 400)
    y += np.sin(2 * np.pi * f1 * tt) * np.exp(-tt * 70)
    j = int(0.05 * SR); y[j:] += np.sin(2 * np.pi * f2 * tt[:n - j]) * np.exp(-tt[:n - j] * 60)
    return y * 0.3

def tick():
    n = int(0.02 * SR)
    return np.random.default_rng(4).standard_normal(n) * np.exp(-np.arange(n) / SR * 300) * 0.12

def pluck(f, d=0.28):
    tt = np.arange(int(d * SR)) / SR
    return (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * 2 * f * tt) + 0.2 * np.sin(2 * np.pi * 3 * f * tt)) * np.exp(-tt * 13) * 0.3

def shaker(g=1.0):
    n = int(0.05 * SR); x = np.random.default_rng(3).standard_normal(n) * np.exp(-np.arange(n) / SR * 90)
    return (x - np.convolve(x, np.ones(5) / 5, "same")) * 0.1 * g

def bell(f, d=0.9, g=0.2):
    tt = np.arange(int(d * SR)) / SR
    return sum(np.sin(2 * np.pi * f * m * tt) * np.exp(-tt * (4 + 3 * j)) * a
               for j, (m, a) in enumerate([(1, 1.0), (2.01, 0.45), (3.0, 0.2)])) * g

def whistle(d=0.56):
    """cartoon falling whistle"""
    tt = np.arange(int(d * SR)) / SR; u = tt / d
    f = 1700.0 * (0.17 ** u)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR + 0.35 * np.sin(2 * np.pi * 9 * tt))
    return y * np.minimum(1, tt * 60) * np.minimum(1, (d - tt) * 40) * 0.3

def thud():
    n = int(0.5 * SR); tt = np.arange(n) / SR
    x = np.random.default_rng(8).standard_normal(n); lp = np.convolve(x, np.ones(40) / 40, "same")
    return np.sin(2 * np.pi * (70 * np.exp(-tt * 14) + 38) * tt) * np.exp(-tt * 9) * 0.9 + lp * np.exp(-tt * 22) * 0.9

NOTE = {"C3": 130.81, "E3": 164.81, "G3": 196.0, "A3": 220.0, "F3": 174.61, "D3": 146.83}
def music():
    n = int(TOTAL * SR) + SR; y = np.zeros(n); spb = 60 / 104.0
    def add(sig, t, g=1.0):
        i = int(t * SR)
        if 0 <= i < n:
            m = min(len(sig), n - i); y[i:i + m] += sig[:m] * g
    riff = ["C3", None, "G3", None, "A3", None, "G3", "E3", "F3", None, "A3", None, "G3", None, "E3", "D3"]
    def groove(t0, t1, g=1.0):
        b = 0
        while t0 + b * spb / 2 < t1:
            tt = t0 + b * spb / 2; nt = riff[b % len(riff)]
            if nt: add(pluck(NOTE[nt]), tt, g)
            if b % 2 == 1: add(shaker(), tt, g)
            if b % 4 == 0: add(sfx_hit(0.25), tt, 0.35 * g)
            b += 1
    groove(0.0, T_WIDE - 0.05)
    L_ = int((T_LEFT - T_WIDE) * SR); tt = np.arange(L_) / SR; u = tt / max(1e-6, T_LEFT - T_WIDE)
    trem = (np.sign(np.sin(2 * np.pi * 110 * tt)) * 0.5 + np.sin(2 * np.pi * 116.5 * tt) * 0.5) * (0.5 + 0.5 * np.sin(2 * np.pi * 13 * tt))
    trem = np.convolve(trem, np.ones(12) / 12, "same") * (0.25 + 0.75 * u) * 0.22
    add(trem, T_WIDE)                                       # tension while the grip goes
    add(whistle(T_THUD - T_LEFT - 0.02), T_LEFT, 1.0); add(thud(), T_THUD, 1.0)
    for j, s_ in enumerate((-9, -5, -2, 3)): add(bell(440.0 * 2 ** (s_ / 12), 1.2, 0.15), T_END + j * 0.05)
    groove(T_END, TOTAL, 1.1)
    for b in range(int((TOTAL - T_END) / spb) + 1):
        if b % 2 == 1: add(clap(), T_END + b * spb, 0.8)
    y = y[:int(TOTAL * SR)]
    fl = int(0.4 * SR); y[-fl:] *= np.linspace(1, 0, fl)
    return y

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
    for st, c in zip(T, clips):
        i = int(st * SR); m = min(len(c), n - i); vo[i:i + m] += c[:m]
    hop = 240
    env = np.array([np.sqrt(np.mean(vo[j:j + hop] ** 2)) for j in range(0, n, hop)])
    env = np.convolve(env, np.ones(15) / 15, "same"); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
    out = vo * 2.0 + music()[:n] * 0.85 * (1 - 0.6 * np.repeat(env, hop)[:n])
    cues = [(0.0, boom(), 0.45)]
    for m in MSGS:
        if m.get("kind") == "sys": cues.append((m["t"], pop(False), 0.7))
        else: cues.append((m["t"] - 0.04, pop(CAST[m["who"]]["side"] == "L"), 0.8))
    for j in range(5): cues.append((T_TYPE + 0.1 + j * 0.14, tick(), 1.0))
    cues += [(T_WIDE - 0.1, sfx_whoosh(), 0.3), (T_END - 0.05, sfx_whoosh(), 0.3)]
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
        sf.write("/home/claude/b3d/audioc.wav", mix(), SR)
        print(round(TOTAL, 2), NF, [round(x, 2) for x in T], "type", round(T_TYPE, 2), "wide", round(T_WIDE, 2),
              "left", round(T_LEFT, 2), "thud", round(T_THUD, 2), "end", round(T_END, 2))
    else:
        k, n = int(sys.argv[2]), int(sys.argv[3])
        a, b = NF * k // n, NF * (k + 1) // n
        out = f"/home/claude/b3d/cpart{k}.mp4"; tmp = out + ".tmp.mp4"
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                              "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close()
        if p.wait() == 0: os.replace(tmp, out)
        else: sys.exit(1)
