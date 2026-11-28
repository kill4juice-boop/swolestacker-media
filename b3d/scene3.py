import bpy, math, sys, json, time, os
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
MODE = argv[0]            # still | pull | scap
OUTDIR = "/home/claude/b3d/frames"
os.makedirs(OUTDIR, exist_ok=True)
RX, RY = (int(argv[1]), int(argv[2])) if len(argv) > 2 else (720, 1280)

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene

# ---------------- materials ----------------
def mat(name, col, rough=0.5, metal=0.0, emit=None, strength=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat: b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m

M_BODY = mat("body", (0.22, 0.22, 0.23), rough=0.35, coat=0.3)
M_JOINT = mat("joint", (1.0, 0.70, 0.30), rough=0.22, metal=1.0)
M_BAR = mat("bar", (0.85, 0.85, 0.88), rough=0.12, metal=1.0)
M_FRAME = mat("frame", (0.03, 0.03, 0.035), rough=0.35, metal=0.8)
M_FLOOR = mat("floor", (0.02, 0.018, 0.016), rough=0.22)
M_WALL = mat("wall", (0.018, 0.016, 0.014), rough=0.85)
M_GOLD = mat("gold", (1.0, 0.72, 0.30), rough=0.2, metal=1.0)

STYLE = "gold"
SC = dict(world=(0.004, 0.0035, 0.003), wall=(0.018, 0.016, 0.014), floor=(0.02, 0.018, 0.016), exp=-1.1,
          lk=1.0, tint=None, ring=(1, .68, .25), delt=(0.30, 0.03, 0.025))
M_WALL = mat("wall_s", SC["wall"], rough=0.9)
M_FLOOR = mat("floor_s", SC["floor"], rough=0.6)
M_BODY = mat("body_s", (0.22, 0.22, 0.23), rough=0.6)
M_DELT = mat("delt_s", SC["delt"], rough=0.5)
if True:
    _dn = M_DELT.node_tree; _db = _dn.nodes["Principled BSDF"]
    _dtc = _dn.nodes.new("ShaderNodeTexCoord"); _dxyz = _dn.nodes.new("ShaderNodeSeparateXYZ"); _dn.links.new(_dtc.outputs["Object"], _dxyz.inputs[0])
    _at = _dn.nodes.new("ShaderNodeMath"); _at.operation = "ARCTAN2"; _dn.links.new(_dxyz.outputs[0], _at.inputs[0]); _dn.links.new(_dxyz.outputs[1], _at.inputs[1])
    _m1 = _dn.nodes.new("ShaderNodeMath"); _m1.operation = "MULTIPLY"; _m1.inputs[1].default_value = 34.0; _dn.links.new(_at.outputs[0], _m1.inputs[0])
    _sn = _dn.nodes.new("ShaderNodeMath"); _sn.operation = "SINE"; _dn.links.new(_m1.outputs[0], _sn.inputs[0])
    _db_ = _dn.nodes.new("ShaderNodeBump"); _db_.inputs["Strength"].default_value = 0.35; _db_.inputs["Distance"].default_value = 0.001
    _dn.links.new(_sn.outputs[0], _db_.inputs["Height"]); _dn.links.new(_db_.outputs["Normal"], _db.inputs["Normal"])
    _cr = _dn.nodes.new("ShaderNodeMix"); _cr.data_type = "RGBA"; _dn.links.new(_sn.outputs[0], _cr.inputs[0])
    _cr.inputs[6].default_value = (*SC["delt"], 1); _cr.inputs[7].default_value = tuple(min(1, c * 1.5) for c in SC["delt"]) + (1,)
    _dn.links.new(_cr.outputs[2], _db.inputs["Base Color"])


def smooth(o):
    for p in o.data.polygons: p.use_smooth = True

def sphere(name, r, m, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=48, ring_count=24)
    o = bpy.context.object; o.name = name; o.scale = scale; smooth(o); o.data.materials.append(m); return o

def cyl(name, r, m):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=1, vertices=40)
    o = bpy.context.object; o.name = name; smooth(o); o.data.materials.append(m); return o

def seg(o, p0, p1):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    o.location = (p0 + p1) / 2
    o.rotation_mode = "QUATERNION"; o.rotation_quaternion = d.to_track_quat("Z", "Y")
    o.scale = (1, 1, d.length)

DEF = "atlas"
DP = dict(wh=0.028, amp=1.0, dome=0.8, fibh=0.0, fibk=1.0, fibp=3, edgew=0.006, edgeh=0.006, fibc=1.4, edge=0.95, erect=0.012)

M_TORSO = bpy.data.materials.new("torso"); M_TORSO.use_nodes = True
_nt = M_TORSO.node_tree; _b = _nt.nodes["Principled BSDF"]; N = _nt.nodes.new; L = _nt.links.new
_b.inputs["Roughness"].default_value = 0.34; _b.inputs["Coat Weight"].default_value = 0.4
_b.inputs["Emission Color"].default_value = (1.0, 0.035, 0.008, 1)
_a1 = N("ShaderNodeVertexColor"); _a1.layer_name = "musA"
_a2 = N("ShaderNodeVertexColor"); _a2.layer_name = "musB"
_s1 = N("ShaderNodeSeparateColor"); L(_a1.outputs["Color"], _s1.inputs["Color"])
_s2 = N("ShaderNodeSeparateColor"); L(_a2.outputs["Color"], _s2.inputs["Color"])
GV = {}
for k in ("lat", "trap", "teres"):
    GV[k] = N("ShaderNodeValue"); GV[k].outputs[0].default_value = 0.0
def _math(op, a, b):
    n = N("ShaderNodeMath"); n.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: L(v, n.inputs[i])
    return n.outputs[0]
def _mix(fac, a, b, blend="MIX"):
    n = N("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = blend
    for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, tuple): sock.default_value = v
        elif isinstance(v, (int, float)): sock.default_value = v
        else: L(v, sock)
    return n.outputs[2]
mLat, mTrap, mTer = _s1.outputs[0], _s1.outputs[1], _s1.outputs[2]
mFib, mEdge, mLow = _s2.outputs[0], _s2.outputs[1], _s2.outputs[2]
# infraspinatus lives in musA alpha
mInf = _a1.outputs["Alpha"]
muscle = _math("MINIMUM", _math("ADD", _math("ADD", mLat, mTrap), _math("ADD", mTer, mInf)), 1.0)
act = _math("MINIMUM", _math("ADD", _math("ADD", _math("MULTIPLY", mLat, GV["lat"].outputs[0]),
                                                 _math("MULTIPLY", mLow, GV["trap"].outputs[0])),
                                 _math("MULTIPLY", mTer, GV["teres"].outputs[0])), 1.0)
mTend = _a2.outputs["Alpha"]
def _scale(x, k): return _math("MULTIPLY", x, k)
def _add(a, b): return _math("ADD", a, b)
# ---- per-pixel fibres computed in the shader (sharp at any resolution) ----
if os.environ.get("SHADERFIB", "1") == "1":
    _tc = N("ShaderNodeTexCoord"); _xyz = N("ShaderNodeSeparateXYZ"); L(_tc.outputs["Object"], _xyz.inputs[0])
    Xs = _math("ABSOLUTE", _xyz.outputs[0], 0.0); Zs = _xyz.outputs[2]
    def _sst(x, a, b):
        n = N("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"
        L(x, n.inputs["Value"]); n.inputs["From Min"].default_value = a; n.inputs["From Max"].default_value = b
        return n.outputs["Result"]
    def _ridge(phase):
        v = _add(0.5, _scale(_math("SINE", phase, 0.0), 0.5))
        return _math("POWER", v, 3.0)
    def _lin(ax, az, c=0.0):
        return _add(_add(_scale(Xs, ax), _scale(Zs, az)), c)
    f_lat = _ridge(_scale(_math("ARCTAN2", _scale(_add(Zs, 0.06), -1.0), _math("SUBTRACT", 0.235, Xs)), 110.0))
    f_low = _ridge(_scale(_lin(0.85, 0.53), 420.0))
    f_mid = _ridge(_scale(Zs, 420.0))
    f_upp = _ridge(_scale(_lin(0.6, -0.8), 420.0))
    f_ter = _ridge(_scale(_lin(-0.8716 / 0.034, 0.4903 / 0.034, (0.8716 * 0.135 + 0.4903 * 0.245) / 0.034), 26.0))
    f_inf = _ridge(_scale(_math("ARCTAN2", _add(Zs, 0.13), _add(Xs, -0.21)), 75.0))
    f_ere = _ridge(_scale(Xs, 600.0))
    mid = _math("MULTIPLY", mTrap, _math("MULTIPLY", _sst(Zs, -0.142, -0.118), _math("SUBTRACT", 1.0, _sst(Zs, -0.057, -0.033))))
    upp = _math("MULTIPLY", mTrap, _sst(Zs, -0.057, -0.033))
    ere = _math("MAXIMUM", _math("SUBTRACT", _math("SUBTRACT", _math("SUBTRACT", mTrap, mLow), mid), upp), 0.0)
    fsum = _add(_add(_add(_math("MULTIPLY", mLat, f_lat), _math("MULTIPLY", mLow, f_low)),
                     _add(_math("MULTIPLY", mid, f_mid), _math("MULTIPLY", upp, f_upp))),
                _add(_add(_math("MULTIPLY", mTer, f_ter), _math("MULTIPLY", mInf, f_inf)), _math("MULTIPLY", ere, f_ere)))
    mFib = _math("MINIMUM", fsum, 1.0)
    _bump = N("ShaderNodeBump"); _bump.inputs["Strength"].default_value = float(os.environ.get("FIBBUMP", "0.5"))
    _bump.inputs["Distance"].default_value = 0.0012
    L(mFib, _bump.inputs["Height"]); L(_bump.outputs["Normal"], _b.inputs["Normal"])
mFib = _scale(mFib, DP["fibc"])
groove = _mix(_math("SUBTRACT", 1.0, _scale(mEdge, DP["edge"])), (0, 0, 0, 1), (1, 1, 1, 1))
P_ = dict(m0=(0.30, 0.028, 0.022), m1=(0.48, 0.075, 0.05), a0=(1.0, 0.42, 0.02), a1=(1.0, 0.62, 0.12),
          gap=(0.16, 0.022, 0.018), em=(1.0, 0.45, 0.04), gk=0.55)
tint = _mix(act, _mix(mFib, P_["m0"] + (1,), P_["m1"] + (1,)), _mix(mFib, P_["a0"] + (1,), P_["a1"] + (1,)))
base = _mix(mTend, _mix(muscle, P_["gap"] + (1,), tint), (0.58, 0.54, 0.48, 1))
L(_mix(1.0, base, groove, "MULTIPLY"), _b.inputs["Base Color"])
_b.inputs["Emission Color"].default_value = P_["em"] + (1,)
_b.inputs["Roughness"].default_value = 0.5
_b.inputs["Coat Weight"].default_value = 0.1
L(_math("MULTIPLY", _scale(_math("MULTIPLY", act, act), P_["gk"]), _math("SUBTRACT", 1.0, _scale(mFib, 0.45))),
  _b.inputs["Emission Strength"])

# ---------------- set ----------------
BAR_Z = 2.40
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0)); bpy.context.object.data.materials.append(M_FLOOR)
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, -2.2, 0), rotation=(math.pi / 2, 0, 0)); bpy.context.object.data.materials.append(M_WALL)
bar = cyl("bar", 0.018, M_BAR); seg(bar, (-0.95, 0, BAR_Z), (0.95, 0, BAR_Z))
for x in (-0.95, 0.95):
    p = cyl("post", 0.035, M_FRAME); seg(p, (x, 0, 0), (x, 0, BAR_Z + 0.06))
    c = sphere("cap", 0.045, M_FRAME); c.location = (x, 0, BAR_Z)
    f = cyl("foot", 0.03, M_FRAME); seg(f, (x, -0.5, 0.03), (x, 0.5, 0.03))
# gold accent ring on the floor
bpy.ops.mesh.primitive_torus_add(major_radius=0.85, minor_radius=0.012, location=(0, 0.25, 0.005))
bpy.context.object.data.materials.append(mat("ring", SC["ring"], rough=0.3, emit=SC["ring"], strength=6))

# ---------------- mannequin parts ----------------
P = {}
P["head"] = sphere("head", 0.105, M_BODY, (1, 1.08, 1.18))
P["neck"] = cyl("neck", 0.045, M_BODY)
import numpy as np
from mathutils import Matrix

def ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def ellipse_line(X, Z, p0, p1, wdt, soft=0.18):
    p0 = np.array(p0); p1 = np.array(p1); d = p1 - p0; L_ = np.linalg.norm(d); d = d / L_
    rx = X - p0[0]; rz = Z - p0[1]
    along = (rx * d[0] + rz * d[1]) / L_; across = (rx * -d[1] + rz * d[0]) / wdt
    r = np.sqrt(((along - 0.5) / 0.5) ** 2 + across ** 2)
    return 1 - ss(1 - soft, 1.0, r), along, across

def masks(X, Y, Z, w):
    back = ss(-0.02, 0.05, Y)
    soft = min(0.9, 0.18 * w / 0.012)
    half = np.where(Z > -0.04, 0.215 - (Z + 0.04) * 1.25, np.where(Z > -0.12, 0.175, 0.108 + (Z + 0.12) * 0.37))
    trap = (1 - ss(half - w, half + w, X)) * ss(-0.42 - w, -0.42 + w, Z) * (1 - ss(0.11 - w, 0.11 + w, Z)) * back
    low = trap * (1 - ss(-0.13 - w, -0.13 + w, Z))
    mid = trap * ss(-0.13 - w, -0.13 + w, Z) * (1 - ss(-0.045 - w, -0.045 + w, Z))
    upp = trap * ss(-0.045 - w, -0.045 + w, Z)
    teres, ta, tc = ellipse_line(X, Z, (0.135, -0.245), (0.225, -0.085), 0.034, soft)
    teres = teres * back * (1 - trap)
    infra = (1 - ss(1 - soft, 1.0, np.sqrt(((X - 0.165) / 0.06) ** 2 + ((Z + 0.17) / 0.07) ** 2))) * back * (1 - trap) * (1 - teres)
    outer = 0.228 + (Z + 0.10) * 0.37
    inner = 0.022 + np.maximum(0, Z + 0.32) * 0.46
    lat = ss(inner - w, inner + w, X) * (1 - ss(outer - w, outer + w, X)) \
        * (1 - ss(-0.075 - w, -0.075 + w, Z)) * ss(-0.45 - w, -0.45 + w, Z) * back
    lat = lat * (1 - trap) * (1 - teres) * (1 - infra)
    erector = ss(0.012 - w * 0.5, 0.012 + w * 0.5, X) * (1 - ss(0.062 - w, 0.062 + w, X)) * ss(-0.64, -0.60, Z) * (1 - ss(-0.36, -0.30, Z)) * back * (1 - lat)
    return dict(back=back, trap=trap, low=low, mid=mid, upp=upp, teres=teres, tc=tc, infra=infra, lat=lat, erector=erector)

def muscle_fields(p):
    X = np.abs(p[:, 0]); Y = p[:, 1]; Z = p[:, 2]
    c = masks(X, Y, Z, 0.012)               # crisp masks: colour regions
    e = masks(X, Y, Z, DP["edgew"])         # edge band width
    hgt = masks(X, Y, Z, DP["wh"])          # height (dome softness)
    lat, trap, teres, infra, low, mid, upp, back = c["lat"], c["trap"], c["teres"], c["infra"], c["low"], c["mid"], c["upp"], c["back"]
    k = DP["fibk"]; pw = DP["fibp"]
    f_lat = (0.5 + 0.5 * np.sin(np.arctan2(-(Z + 0.06), 0.235 - X) * 110.0 * k)) ** pw
    f_low = (0.5 + 0.5 * np.sin(420 * k * (X * 0.85 + Z * 0.53))) ** pw
    f_mid = (0.5 + 0.5 * np.sin(420 * k * Z)) ** pw
    f_upp = (0.5 + 0.5 * np.sin(420 * k * (X * 0.6 - Z * 0.8))) ** pw
    f_ter = (0.5 + 0.5 * np.sin(c["tc"] * 26.0 * k)) ** pw
    f_inf = (0.5 + 0.5 * np.sin(np.arctan2(Z + 0.13, X - 0.21) * 75.0 * k)) ** pw
    f_ere = (0.5 + 0.5 * np.sin(X * 600 * k)) ** pw
    fib = lat * f_lat + low * f_low + mid * f_mid + upp * f_upp + teres * f_ter + infra * f_inf + c["erector"] * f_ere * (DP["erect"] > 0)
    ed = lambda m: m * (1 - m) * 4
    edge = np.clip(np.maximum.reduce([ed(e["lat"]), ed(e["low"] + e["mid"] + e["upp"]), ed(e["low"]), ed(e["mid"]),
                                      ed(e["teres"]), ed(e["infra"])] + ([ed(e["erector"])] if DP["erect"] > 0 else [])), 0, 1)
    spine = np.exp(-(X / 0.016) ** 2) * back * ss(-0.56, -0.5, Z) * (1 - ss(0.04, 0.1, Z))
    fhw = 0.065 * np.clip(1 - ((Z + 0.47) / 0.12) ** 2, 0, 1)
    fascia = back * (1 - ss(fhw - 0.012, fhw + 0.012, X)) * (fhw > 0.004) * (1 - lat) * (1 - trap)
    tend = np.maximum(fascia, (1 - ss(0.85, 1.0, X / 0.032 + np.abs(Z + 0.07) / 0.085)) * trap)
    dm = lambda m: np.clip(m, 0, 1) ** DP["dome"]
    bulk = 1 + 0.6 * ss(-0.35, -0.12, Z) * (DP["dome"] < 1)
    h = DP["amp"] * (0.024 * dm(hgt["lat"]) * bulk + 0.017 * dm(hgt["trap"]) + 0.022 * dm(hgt["teres"]) + 0.016 * dm(hgt["infra"])) \
        + DP["erect"] * dm(hgt["erector"]) + DP["fibh"] * fib - DP["edgeh"] * edge - 0.004 * spine + 0.004 * fascia
    # erector spinae count as muscle (resting colour) where visible
    trap_c = np.clip(trap + (c["erector"] * (1 - fascia) if DP["erect"] > 0 else 0), 0, 1)
    return (lat, trap_c, teres, infra), (fib, edge, low, tend), h

PROF = np.array([  # Z, rx, ry  (relative to shoulder centre)
    [-0.68, 0.10, 0.075], [-0.62, 0.135, 0.095], [-0.54, 0.158, 0.105], [-0.46, 0.152, 0.100],
    [-0.38, 0.142, 0.098], [-0.28, 0.170, 0.110], [-0.18, 0.205, 0.124], [-0.10, 0.222, 0.130],
    [-0.03, 0.212, 0.124], [0.03, 0.165, 0.105], [0.08, 0.090, 0.075], [0.11, 0.050, 0.050]])

def build_torso():
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=480, ring_count=320)
    o = bpy.context.object; o.name = "torso"; me = o.data
    n = len(me.vertices); co = np.zeros(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    nz = co[:, 2]; rho = np.sqrt(co[:, 0] ** 2 + co[:, 1] ** 2); rho[rho < 1e-6] = 1e-6
    Z = PROF[0, 0] + (nz + 1) / 2 * (PROF[-1, 0] - PROF[0, 0])
    rx = np.interp(Z, PROF[:, 0], PROF[:, 1]); ry = np.interp(Z, PROF[:, 0], PROF[:, 2])
    cap = np.sqrt(np.clip(1 - np.abs(nz) ** 12, 0, 1))
    new = np.stack([rx * co[:, 0] / rho * cap, ry * co[:, 1] / rho * cap, Z], 1)
    me.vertices.foreach_set("co", new.ravel()); me.update()
    nrm = np.zeros(n * 3); me.vertices.foreach_get("normal", nrm); nrm = nrm.reshape(-1, 3)
    A1, A2, h = muscle_fields(new)
    new = new + nrm * h[:, None]; me.vertices.foreach_set("co", new.ravel())
    for nm, chans in (("musA", A1), ("musB", A2)):
        ca = me.color_attributes.new(nm, "FLOAT_COLOR", "POINT")
        ca.data.foreach_set("color", np.stack(chans, 1).astype(np.float32).ravel())
    me.update(); smooth(o); me.materials.append(M_TORSO); return o

P["torso"] = build_torso()
for side in ("L", "R"):
    P["delt" + side] = sphere("delt" + side, 0.082, M_DELT)
    P["uarm" + side] = cyl("uarm" + side, 0.048, M_BODY)
    P["farm" + side] = cyl("farm" + side, 0.04, M_BODY)
    P["hand" + side] = sphere("hand" + side, 0.045, M_BODY, (1, 1, 1.3))
    P["thigh" + side] = cyl("thigh" + side, 0.07, M_BODY)
    P["shin" + side] = cyl("shin" + side, 0.052, M_BODY)
    P["foot" + side] = sphere("foot" + side, 0.05, M_BODY, (0.9, 2.0, 0.8))
    for j in ("elbow", "wrist", "hip", "knee", "ankle"):
        P[j + side] = sphere(j + side, {"elbow": .054, "wrist": .045, "hip": .078, "knee": .074, "ankle": .056}[j], M_JOINT)

UA, FA = 0.30, 0.31   # upper arm, forearm (to grip)

def ik(sh, hand, pole):
    sh, hand, pole = Vector(sh), Vector(hand), Vector(pole)
    d = hand - sh; dist = min(d.length, UA + FA - 1e-4); dh = d.normalized()
    ca = (UA ** 2 + dist ** 2 - FA ** 2) / (2 * UA * dist); ca = max(-1, min(1, ca)); sa = math.sqrt(1 - ca * ca)
    perp = (pole - pole.dot(dh) * dh).normalized()
    return sh + UA * (ca * dh + sa * perp)

def ease(x): x = max(0, min(1, x)); return x * x * (3 - 2 * x)

def pose(u, s, t):
    """u: pull height 0..1, s: scapular depression 0..1, t: seconds (for idle sway)"""
    ty = 0.20 + 0.06 * u
    sz = 1.79 + 0.50 * u + 0.055 * s
    sway = 0.0
    C = Vector((sway, ty, sz))
    # torso
    P["torso"].location = C
    # neck + head (shoulders down => longer neck)
    nk = 0.13 + 0.05 * s
    seg(P["neck"], C + Vector((0, -0.01, -0.02)), C + Vector((0, -0.02, nk)))
    P["head"].location = C + Vector((0, -0.03, nk + 0.12))
    P["head"].rotation_euler = (-0.15 * u, 0, 0)
    pts = {}
    for side, sx in (("L", -1), ("R", 1)):
        sh = C + Vector((sx * 0.215, 0.0, -0.02 - 0.02 * s))
        hand = Vector((sx * 0.44, 0.0, BAR_Z - 0.01))
        el = ik(sh, hand, Vector((sx * 1.0, 0.35, -0.5)))
        P["delt" + side].location = sh
        seg(P["uarm" + side], sh, el); seg(P["farm" + side], el, hand)
        P["elbow" + side].location = el; P["wrist" + side].location = hand + (sh - hand).normalized() * 0.05
        P["hand" + side].location = hand
        hip = C + Vector((sx * 0.095, 0.0, -0.57))
        bend = 0.35 + 0.15 * u
        knee = hip + Vector((sx * 0.01, 0.42 * math.sin(bend * 0.5), -0.42 * math.cos(bend * 0.5)))
        ank = knee + Vector((0, 0.40 * math.sin(bend * 1.6), -0.40 * math.cos(bend * 1.6)))
        seg(P["thigh" + side], hip, knee); seg(P["shin" + side], knee, ank)
        P["hip" + side].location = hip; P["knee" + side].location = knee; P["ankle" + side].location = ank
        P["foot" + side].location = ank + Vector((0, -0.04, -0.04))
        pts["lat" + side] = C + Vector((sx * 0.175, 0.095, -0.27))
        pts["trap" + side] = C + Vector((sx * 0.06, 0.125, -0.25))
        pts["teres" + side] = C + Vector((sx * 0.19, 0.10, -0.16))
    return pts

def set_glow(lat, trap=0.0, teres=None):
    GV["lat"].outputs[0].default_value = lat
    GV["trap"].outputs[0].default_value = trap
    GV["teres"].outputs[0].default_value = lat * 0.9 if teres is None else teres

# ---------------- lights & camera ----------------
def area(loc, energy, col, size, target=(0, 0.2, 1.8)):
    bpy.ops.object.light_add(type="AREA", location=loc); L = bpy.context.object
    L.data.energy = energy * SC["lk"]; L.data.color = SC["tint"] or col; L.data.size = size
    d = Vector(target) - Vector(loc); L.rotation_mode = "QUATERNION"; L.rotation_quaternion = d.to_track_quat("-Z", "Y")
area((2.2, 2.6, 3.4), 170, (1.0, 0.93, 0.85), 1.6)           # key, behind-right
area((-2.6, 1.2, 2.6), 260, (1.0, 0.72, 0.35), 1.0)          # gold rim left
area((2.4, -1.4, 2.4), 300, (1.0, 0.70, 0.32), 0.8)          # gold rim right-front
area((0, 0.6, 4.6), 45, (1.0, 1.0, 1.0), 2.0, (0, 0.3, 1.2)) # top fill
bpy.ops.object.light_add(type="SPOT", location=(0, 1.5, 4.5)); sp = bpy.context.object
sp.data.energy = 700 * SC["lk"]; sp.data.color = SC["tint"] or (1, .68, .3); sp.data.spot_size = 0.6; sp.data.spot_blend = 1.0
d = Vector((0, -2.2, 1.9)) - sp.location; sp.rotation_mode = "QUATERNION"; sp.rotation_quaternion = d.to_track_quat("-Z", "Y")

area((-1.6, 0.9, 1.9), 260, (1.0, 0.95, 0.9), 0.6, (0, 0.25, 1.8))
W_ = bpy.data.worlds.new("w"); S.world = W_; W_.use_nodes = True
W_.node_tree.nodes["Background"].inputs[0].default_value = (*SC["world"], 1)

CAM = os.environ.get("CAM", "A")
if CAM == "A":
    bpy.ops.object.camera_add(location=(1.05, 3.55, 1.55)); lens = 38; tgt = Vector((0.02, 0.15, 1.72))
else:
    bpy.ops.object.camera_add(location=(0.0, 1.85, 1.70)); lens = float(os.environ.get("CLENS", "50")); tgt = Vector((0.0, 0.2, 1.60))
cam = bpy.context.object; S.camera = cam
cam.data.lens = lens; cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 36
d = tgt - cam.location
cam.rotation_mode = "QUATERNION"; cam.rotation_quaternion = d.to_track_quat("-Z", "Y")
cam.data.dof.use_dof = os.environ.get("DOF", "1") == "1"; cam.data.dof.focus_distance = d.length; cam.data.dof.aperture_fstop = 2.2

# ---------------- render settings ----------------
R = S.render
R.engine = "CYCLES"; R.resolution_x, R.resolution_y = RX, RY; R.resolution_percentage = 100
R.use_persistent_data = True
S.cycles.device = "CPU"; S.cycles.samples = int(os.environ.get("SAMPLES", "8")); S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.denoising_prefilter = os.environ.get("PREF", "ACCURATE")
S.cycles.denoising_quality = os.environ.get("DQ", "HIGH")
S.cycles.adaptive_threshold = float(os.environ.get("ATH", "0.01"))
_B = int(os.environ.get("BOUNCES", "4"))
S.cycles.max_bounces = _B; S.cycles.diffuse_bounces = min(2, _B); S.cycles.glossy_bounces = min(2, _B); S.cycles.transmission_bounces = 0
S.cycles.caustics_reflective = False; S.cycles.caustics_refractive = False
S.cycles.use_light_tree = os.environ.get("LTREE", "1") == "1"
if os.environ.get("HALF") == "1":   # symmetric close-up: render left half only, mirror later
    R.use_border = True; R.use_crop_to_border = False
    R.border_min_x, R.border_max_x, R.border_min_y, R.border_max_y = 0.0, 0.52, 0.0, 1.0
S.cycles.use_adaptive_sampling = True
VT = os.environ.get("VT", "Standard")
S.view_settings.view_transform = VT
if VT == "AgX": S.view_settings.look = "AgX - Punchy"
S.view_settings.exposure = SC["exp"] + float(os.environ.get("EXPADJ", "0"))
R.image_settings.file_format = "JPEG"; R.image_settings.quality = 94

def render(path):
    bpy.ops.render.render(write_still=False)
    bpy.data.images["Render Result"].save_render(filepath=path)

def screen(p):
    v = world_to_camera_view(S, cam, Vector(p)); return [v.x, 1 - v.y]

if MODE == "still":
    u = float(argv[3]); s_ = float(argv[4])
    pts = pose(u, s_, 0); set_glow(float(argv[5]), float(argv[6]) if len(argv) > 6 else 0.0)
    if CAM == "C":
        cz = 1.79 + 0.50 * u + 0.055 * s_
        cam.location = Vector((0.0, 1.85, cz - 0.02)); dd = Vector((0.0, 0.2, cz - 0.22)) - cam.location
        cam.rotation_quaternion = dd.to_track_quat("-Z", "Y"); cam.data.dof.focus_distance = dd.length
    t0 = time.time(); render(f"/home/claude/b3d/still.jpg"); print("TIME", round(time.time() - t0, 2))
else:
    n = 24 if MODE == "pull" else 16
    a, b = int(argv[3]), int(argv[4])
    meta = {}
    for k in range(a, b):
        x = ease(k / n)
        if MODE == "pull":
            u = x; s_ = min(1, u * 3); g = ease(min(1, u * 1.4)); gl = (g, 0.35 * ease(min(1, u * 4)))
        else:
            u = 0; s_ = x; g = x; gl = (0.2 * x, x, 0.0)
        pts = pose(u, s_, 0); set_glow(*gl)
        if CAM == "C":
            cz = 1.79 + 0.50 * u + 0.055 * s_
            cam.location = Vector((0.0, 1.85, cz - 0.02))
            dd = Vector((0.0, 0.2, cz - 0.22)) - cam.location
            cam.rotation_quaternion = dd.to_track_quat("-Z", "Y"); cam.data.dof.focus_distance = dd.length
            bpy.context.view_layer.update()
            pts = {k_: v_ for k_, v_ in pts.items()}
        t0 = time.time()
        render(f"{OUTDIR}/{CAM}_{MODE}_{k:02d}.jpg")
        meta[k] = {kk: screen(vv) for kk, vv in pts.items()}; meta[k]["g"] = g
        print("frame", CAM, MODE, k, round(time.time() - t0, 1), flush=True)
    json.dump(meta, open(f"{OUTDIR}/{CAM}_{MODE}_meta_{a}.json", "w"))
