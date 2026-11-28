import sys, os, math, json, subprocess
import numpy as np, soundfile as sf
sys.path.insert(0, "/home/claude/reel")
from render import FPS

SR = 24000
GAP = 0.35
LEAD = 0.4

# ---------------- audio ----------------
def build_audio(prefix, n):
    clips = [sf.read(f"{prefix}_{i}.wav")[0] for i in range(n)]
    starts, t = [], LEAD
    for c in clips:
        starts.append(t); t += len(c) / SR + GAP
    total = t + 0.6
    vo = np.zeros(int(total * SR))
    for s, c in zip(starts, clips):
        i = int(s * SR); vo[i:i + len(c)] += c
    return vo, starts, [len(c) / SR for c in clips], total

def envelope(vo):
    hop = SR // FPS
    env = np.array([np.sqrt(np.mean(vo[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(len(vo) // hop + 1)])
    env = env / (np.percentile(env, 95) + 1e-9)
    sm = np.copy(env)
    for i in range(1, len(sm)): sm[i] = max(env[i], sm[i - 1] * 0.55)
    return np.clip(sm, 0, 1)

def sfx_whoosh(d=0.35):
    n = int(d * SR); x = np.random.default_rng(1).standard_normal(n)
    t = np.linspace(0, 1, n); win = np.sin(np.pi * t) ** 2
    y = np.zeros(n); a = 0.0
    for i in range(n):  # sweeping one-pole lowpass
        k = 0.02 + 0.5 * t[i]; a += k * (x[i] - a); y[i] = a
    return y * win * 0.5

def sfx_hit(d=0.4):
    t = np.arange(int(d * SR)) / SR
    f = 120 * np.exp(-t * 18) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * 0.8

def beat(total, bpm=96):
    n = int(total * SR); y = np.zeros(n); spb = 60 / bpm
    kick = sfx_hit(0.3) * 0.9
    rng = np.random.default_rng(3)
    hat = rng.standard_normal(int(0.05 * SR)) * np.exp(-np.arange(int(0.05 * SR)) / SR * 90) * 0.18
    hat = hat - np.convolve(hat, np.ones(6) / 6, "same")
    bass_notes = [55, 55, 65.4, 49]
    b = 0
    while b * spb < total:
        i = int(b * spb * SR)
        if b % 2 == 0: y[i:i + len(kick)] += kick[:n - i]
        j = int((b + 0.5) * spb * SR)
        if j < n: y[j:j + len(hat)] += hat[:n - j]
        if b % 4 == 0:
            f = bass_notes[(b // 4) % 4]; L = int(spb * 4 * SR); tt = np.arange(min(L, n - i)) / SR
            y[i:i + len(tt)] += 0.12 * np.sin(2 * np.pi * f * tt) * np.exp(-tt * 0.6)
        b += 1
    fade = np.ones(n); fl = int(0.8 * SR); fade[-fl:] = np.linspace(1, 0, fl)
    return y * fade * 0.35

def mix(vo, total, cues):
    n = len(vo); out = vo * 1.0 + beat(total)[:n]
    wh, ht = sfx_whoosh(), sfx_hit()
    for t, kind in cues:
        s = sfx_whoosh() if kind == "w" else ht
        i = int(t * SR); m = min(len(s), n - i)
        if m > 0: out[i:i + m] += s[:m] * (0.35 if kind == "w" else 0.5)
    return out / max(1.0, np.abs(out).max() / 0.95)
