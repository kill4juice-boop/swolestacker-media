# Renders the back-muscle quiz frames by patching scene3.py at load time.
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "scene3.py")).read()

PATCHES = [
 ('''act = _math("MINIMUM", _math("ADD", _math("ADD", _math("MULTIPLY", mLat, GV["lat"].outputs[0]),
                                                 _math("MULTIPLY", mLow, GV["trap"].outputs[0])),
                                 _math("MULTIPLY", mTer, GV["teres"].outputs[0])), 1.0)
''', ''),
 ('for k in ("lat", "trap", "teres"):', 'for k in ("lat", "trap", "teres", "trapall", "infra", "ere"):'),
 ('mFib = _scale(mFib, DP["fibc"])\n', '''_g = lambda k: GV[k].outputs[0]
trapOnly = _math("MAXIMUM", _math("SUBTRACT", _math("SUBTRACT", mTrap, ere), mLow), 0.0)
act = _math("MINIMUM", _add(_add(_add(_math("MULTIPLY", mLat, _g("lat")), _math("MULTIPLY", mLow, _g("trap"))),
                                 _add(_math("MULTIPLY", mTer, _g("teres")), _math("MULTIPLY", trapOnly, _g("trapall")))),
                            _add(_math("MULTIPLY", mInf, _g("infra")), _math("MULTIPLY", ere, _g("ere")))), 1.0)
mFib = _scale(mFib, DP["fibc"])
'''),
 ('''        pts["teres" + side] = C + Vector((sx * 0.19, 0.10, -0.16))''', '''        pts["teres" + side] = C + Vector((sx * 0.19, 0.10, -0.16))
        pts["trapall" + side] = C + Vector((sx * 0.09, 0.125, 0.0))
        pts["delt" + side] = sh + Vector((sx * 0.02, 0.07, 0.0))
        pts["infra" + side] = C + Vector((sx * 0.16, 0.12, -0.17))
        pts["ere" + side] = C + Vector((sx * 0.035, 0.105, -0.52))
        pts["lowtrap" + side] = C + Vector((sx * 0.05, 0.128, -0.24))'''),
 ('if MODE == "still":', '''def set_q(name, g):
    for k_ in GV: GV[k_].outputs[0].default_value = 0.0
    if name == "lat": GV["lat"].outputs[0].default_value = g
    elif name == "traps": GV["trapall"].outputs[0].default_value = g
    elif name == "lowtrap": GV["trap"].outputs[0].default_value = g
    elif name in ("teres", "infra", "ere"): GV[name].outputs[0].default_value = g
    dg = g if name == "delt" else 0.0
    _db.inputs["Emission Color"].default_value = (1.0, 0.45, 0.04, 1)
    _db.inputs["Emission Strength"].default_value = 0.55 * dg * dg
    r0 = SC["delt"]; lo = (1.0, 0.42, 0.02); hi = (1.0, 0.62, 0.12)
    _cr.inputs[6].default_value = tuple(r0[i] * (1 - dg) + lo[i] * dg for i in range(3)) + (1,)
    _cr.inputs[7].default_value = tuple(min(1, r0[i] * 1.5) * (1 - dg) + hi[i] * dg for i in range(3)) + (1,)

if MODE == "quiz":
    u, s_ = 0.0, 0.3
    pts = pose(u, s_, 0)
    cz = 1.79 + 0.50 * u + 0.055 * s_
    cam.location = Vector((0.0, 1.85, cz - 0.02)); dd = Vector((0.0, 0.2, cz - 0.22)) - cam.location
    cam.rotation_quaternion = dd.to_track_quat("-Z", "Y"); cam.data.dof.focus_distance = dd.length
    bpy.context.view_layer.update()
    json.dump({kk: screen(vv) for kk, vv in pts.items()}, open(f"{OUTDIR}/Q_meta.json", "w"))
    for nm in os.environ.get("QNAMES", "idle lat traps delt lowtrap teres infra").split():
        for k in ([0] if nm == "idle" else range(1, 9)):
            set_q(nm, 0.0 if nm == "idle" else ease(k / 8))
            t0 = time.time()
            render(f"{OUTDIR}/Q_{nm}_{k}.jpg")
            print("frame Q", nm, k, round(time.time() - t0, 1), flush=True)
elif MODE == "still":'''),
]
for a, b in PATCHES:
    assert src.count(a) == 1, a[:60]
    src = src.replace(a, b)
exec(compile(src, os.path.join(HERE, "scene3.py"), "exec"))
