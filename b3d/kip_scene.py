# Kipping pull-up + side-on camera, by patching scene3.py at load time.
#   CAM=K  : side-on camera so the swing reads on screen
#   MODE kip a b : renders a looping kip cycle (30 frames = one rep at 30 fps) as K_kip_XX.jpg
import os, sys, math
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "scene3.py")).read()

PATCHES = [
 ('def pose(u, s, t):', 'KIP = {"dy": 0.0, "pitch": 0.0, "phi": 0.0, "knee": 0.0}\ndef pose(u, s, t):'),
 ('    C = Vector((sway, ty, sz))\n',
  '    C = Vector((sway, ty + KIP["dy"], sz))\n    RT = Matrix.Rotation(KIP["pitch"], 3, "X"); RL = Matrix.Rotation(-KIP["phi"], 3, "X")\n'
  '    P["torso"].rotation_euler = (KIP["pitch"], 0, 0)\n'),
 ('    seg(P["neck"], C + Vector((0, -0.01, -0.02)), C + Vector((0, -0.02, nk)))\n',
  '    seg(P["neck"], C + RT @ Vector((0, -0.01, -0.02)), C + RT @ Vector((0, -0.02, nk)))\n'),
 ('    P["head"].location = C + Vector((0, -0.03, nk + 0.12))\n',
  '    P["head"].location = C + RT @ Vector((0, -0.03, nk + 0.12))\n'),
 ('        sh = C + Vector((sx * 0.215, 0.0, -0.02 - 0.02 * s))\n',
  '        sh = C + RT @ Vector((sx * 0.215, 0.0, -0.02 - 0.02 * s))\n'),
 ('        hip = C + Vector((sx * 0.095, 0.0, -0.57))\n',
  '        hip = C + RT @ Vector((sx * 0.095, 0.0, -0.57))\n'),
 ('        bend = 0.35 + 0.15 * u\n', '        bend = 0.35 + 0.15 * u + KIP["knee"]\n'),
 ('        knee = hip + Vector((sx * 0.01, 0.42 * math.sin(bend * 0.5), -0.42 * math.cos(bend * 0.5)))\n',
  '        knee = hip + RL @ Vector((sx * 0.01, 0.42 * math.sin(bend * 0.5), -0.42 * math.cos(bend * 0.5)))\n'),
 ('        ank = knee + Vector((0, 0.40 * math.sin(bend * 1.6), -0.40 * math.cos(bend * 1.6)))\n',
  '        ank = knee + RL @ Vector((0, 0.40 * math.sin(bend * 1.6), -0.40 * math.cos(bend * 1.6)))\n'),
 ('else:\n    bpy.ops.object.camera_add(location=(0.0, 1.85, 1.70))',
  'elif CAM == "K":\n    bpy.ops.object.camera_add(location=(2.75, 2.45, 1.62)); lens = 40; tgt = Vector((0.0, 0.32, 1.76))\n'
  'else:\n    bpy.ops.object.camera_add(location=(0.0, 1.85, 1.70))'),
 ('if MODE == "still":', '''def _cr(p0, p1, p2, p3, t):
    return 0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
#        phase   u     dy     pitch  phi    knee  lat-glow
KEYS = [(0.00, 0.00, -0.14,  0.26, -0.80, 0.05, 0.10),   # arch: chest through, legs back
        (0.28, 0.10,  0.12, -0.30,  1.10, 0.15, 0.15),   # hollow: hips snap, legs forward
        (0.50, 1.00,  0.03, -0.12,  0.75, 0.45, 0.45),   # thrown to the top
        (0.62, 0.92,  0.02, -0.06,  0.50, 0.40, 0.40),
        (0.82, 0.22,  0.07,  0.04, -0.05, 0.18, 0.15),   # push away, drop
        (1.00, 0.00, -0.14,  0.26, -0.80, 0.05, 0.10)]
def kip_at(p):
    p %= 1.0
    ks = KEYS[:-1]; n = len(ks)
    for i in range(n):
        a = ks[i]; b = KEYS[i + 1]
        if a[0] <= p < b[0] or (i == n - 1 and p >= a[0]):
            t = (p - a[0]) / (b[0] - a[0]); pa = ks[(i - 1) % n]; pb = KEYS[(i + 2) % n] if i + 2 < len(KEYS) else ks[1]
            return [_cr(pa[j], a[j], b[j], pb[j], t) for j in range(1, 7)]

if MODE == "kip":
    a, b = int(argv[3]), int(argv[4])
    for k in range(a, b):
        u, dy, pitch, phi, knee, gl = kip_at(k / 30.0)
        u = max(0.0, min(1.0, u))
        KIP.update(dy=dy, pitch=pitch, phi=phi, knee=max(0.0, knee))
        pose(u, min(1, u * 2), 0); set_glow(max(0.0, gl), 0.1 * u)
        t0 = time.time()
        render(f"{OUTDIR}/{CAM}_kip_{k:02d}.jpg")
        print("frame", CAM, "kip", k, round(time.time() - t0, 1), flush=True)
elif MODE == "still":'''),
]
for a, b in PATCHES:
    assert src.count(a) == 1, a[:70]
    src = src.replace(a, b)
if "from mathutils import" in src and "Matrix" not in src.split("from mathutils import", 1)[1].split("\n", 1)[0]:
    src = src.replace("from mathutils import", "from mathutils import Matrix,", 1)
exec(compile(src, os.path.join(HERE, "scene3.py"), "exec"))
