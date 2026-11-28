# Renders the "grip gives out" fall by patching scene3.py at load time: the hands let go and the body drops out of shot.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "scene3.py")).read()

PATCHES = [
 ('def pose(u, s, t):', 'FALL = {"d": 0.0, "f": 0.0}\ndef pose(u, s, t):'),
 ('    sz = 1.79 + 0.50 * u + 0.055 * s\n', '    sz = 1.79 + 0.50 * u + 0.055 * s - FALL["d"]\n'),
 ('        hand = Vector((sx * 0.44, 0.0, BAR_Z - 0.01))\n',
  '''        hand = Vector((sx * 0.44, 0.0, BAR_Z - 0.01))
        if FALL["f"] > 0:                                   # let go: arms flail up and out
            f_ = FALL["f"]; hand = sh + Vector((sx * (0.225 + 0.24 * f_), 0.06 * f_, 0.62 - 0.14 * f_))
'''),
 ('        bend = 0.35 + 0.15 * u\n', '        bend = 0.35 + 0.15 * u + 0.55 * FALL["f"]\n'),
 ('if MODE == "still":', '''if MODE == "fall":
    a, b = int(argv[3]), int(argv[4])
    set_glow(0.0, 0.0)
    for k in range(a, b):
        tt = max(0, k - 2) / 30.0                           # two frames of slipping, then free fall
        FALL["d"] = 4.9 * tt * tt; FALL["f"] = min(1.0, max(0, k - 1) / 10.0)
        pose(0.0, 0.0, 0)
        t0 = time.time()
        render(f"{OUTDIR}/{CAM}_fall_{k:02d}.jpg")
        print("frame", CAM, "fall", k, round(time.time() - t0, 1), flush=True)
elif MODE == "still":'''),
]
for a, b in PATCHES:
    assert src.count(a) == 1, a[:60]
    src = src.replace(a, b)
exec(compile(src, os.path.join(HERE, "scene3.py"), "exec"))
