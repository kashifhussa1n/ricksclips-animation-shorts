"""The example scene (golden-hour plaza, one cut-out character), built and rendered headless in Blender 4.5 (EEVEE Next).

Everything is timed in SECONDS, then converted to frames with the chosen fps, so the
30 fps and 60 fps renders show exactly the same motion.

  python tools/render.py --fps 30 --mode anim --out <dir>            (or: blender -b --factory-startup -P src/build_scene.py -- ...)
  python tools/render.py --fps 30 --mode stills --times 0,2.3,4.5 --pct 50 --out <dir>
"""
import bpy, bmesh, json, math, os, random, sys, time
from mathutils import Vector, Matrix

# ------------------------------------------------------------------ args
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
A = dict(fps=30, mode="stills", out="out", times="0.5,2.4,4.6", pct=100, samples=32, save="", debugtwin="0", cardshadow="0", topcam="0",
         cam="ours", fill="1", demo="", audit="1", pop="1", char="")
for i in range(0, len(argv), 2):
    A[argv[i].lstrip("-")] = argv[i + 1]
A["out"] = os.path.abspath(A["out"])   # Blender resolves a relative render path against C:\, not the working folder
FPS = int(A["fps"]); PCT = int(A["pct"]); SAMPLES = int(A["samples"])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skill import shade, sunaim, audit
CHAR = A["char"] or os.path.join(ROOT, "assets", "char")
DUR = 6.0
random.seed(7)

def F(t):                      # seconds -> (fractional) frame
    return 1 + t * FPS

# ------------------------------------------------------------------ reset
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps, sc.render.fps_base = FPS, 1.0
sc.frame_start, sc.frame_end = 1, int(round(DUR * FPS))
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, PCT
sc.render.engine = "BLENDER_EEVEE_NEXT"
ee = sc.eevee
ee.taa_render_samples = SAMPLES
ee.use_raytracing = True
ee.ray_tracing_method = "SCREEN"
ee.ray_tracing_options.resolution_scale = "1"
ee.ray_tracing_options.trace_max_roughness = 0.6
ee.use_fast_gi = True
ee.use_shadows = True
ee.shadow_ray_count = 2
ee.shadow_step_count = 8
ee.use_volumetric_shadows = True
ee.volumetric_tile_size = "8"
ee.volumetric_samples = 48
ee.volumetric_start, ee.volumetric_end = 0.5, 260
ee.use_gtao = True
sc.render.use_motion_blur = True
sc.render.motion_blur_shutter = 0.5
sc.view_settings.view_transform = "AgX"
for look in ("AgX - Punchy", "Punchy", "AgX - Medium High Contrast"):
    try:
        sc.view_settings.look = look; break
    except TypeError:
        pass
sc.view_settings.exposure = 0.0

# ------------------------------------------------------------------ helpers
def link(ob, coll=None):
    (coll or sc.collection).objects.link(ob); return ob

def new_mat(name, color=(0.8, 0.8, 0.8), rough=0.5, emit=None, emit_str=0.0, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_str
    return m

def hexc(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x ** 2.2 for x in c)     # sRGB -> linear (approx)

def nodes(m):
    return m.node_tree.nodes, m.node_tree.links

def obj_from_bm(name, bm, mats):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    return link(bpy.data.objects.new(name, me))

def bm_box(bm, c, s, mi=0):
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*s, 1)))
    for f in {f for v in r["verts"] for f in v.link_faces}:
        f.material_index = mi

def bevel(ob, w=0.03, seg=2):
    md = ob.modifiers.new("bev", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"
    return ob

def key(ob, path, val, t, idx=None):
    if idx is None:
        setattr(ob, path, val); ob.keyframe_insert(path, frame=F(t))
    else:
        getattr(ob, path)[idx] = val; ob.keyframe_insert(path, index=idx, frame=F(t))

def set_interp(ob, mode, path_prefix=None):
    ad = ob.animation_data
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if path_prefix is None or fc.data_path.startswith(path_prefix):
            for k in fc.keyframe_points:
                k.interpolation = mode

# ------------------------------------------------------------------ world: sky gradient + sun glow + haze
SUN_DIR = Vector((-1.0, -0.62, 0.30)).normalized()         # direction TO the sun (low, left-front)
w = bpy.data.worlds.new("Sky"); sc.world = w; w.use_nodes = True
wn, wl = w.node_tree.nodes, w.node_tree.links
wn.clear()
tc = wn.new("ShaderNodeTexCoord"); sep = wn.new("ShaderNodeSeparateXYZ"); wl.new(tc.outputs["Generated"], sep.inputs[0])
mr = wn.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = -0.04, 0.75
wl.new(sep.outputs["Z"], mr.inputs[0])
ramp = wn.new("ShaderNodeValToRGB"); cr = ramp.color_ramp
cr.elements[0].position, cr.elements[0].color = 0.0, (*hexc("#FFB27A"), 1)
cr.elements[1].position, cr.elements[1].color = 1.0, (*hexc("#4A80CC"), 1)
for p, h in ((0.10, "#FFD7AE"), (0.30, "#B5D2F0"), (0.60, "#6E9EDC")):
    e = cr.elements.new(p); e.color = (*hexc(h), 1)
wl.new(mr.outputs[0], ramp.inputs[0])
dot = wn.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"; dot.inputs[1].default_value = SUN_DIR
wl.new(tc.outputs["Generated"], dot.inputs[0])
pw = wn.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 18.0; pw.use_clamp = False
mx = wn.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; mx.inputs[1].default_value = 0.0
wl.new(dot.outputs["Value"], mx.inputs[0]); wl.new(mx.outputs[0], pw.inputs[0])
glow = wn.new("ShaderNodeMix"); glow.data_type = "RGBA"; glow.blend_type = "ADD"
glow.inputs["B"].default_value = (*hexc("#FFB067"), 1)
gm = wn.new("ShaderNodeMath"); gm.operation = "MULTIPLY"; gm.inputs[1].default_value = 1.6
wl.new(pw.outputs[0], gm.inputs[0]); wl.new(gm.outputs[0], glow.inputs["Factor"]); wl.new(ramp.outputs["Color"], glow.inputs["A"])
pw2 = wn.new("ShaderNodeMath"); pw2.operation = "POWER"; pw2.inputs[1].default_value = 2500.0
wl.new(mx.outputs[0], pw2.inputs[0])
dm = wn.new("ShaderNodeMath"); dm.operation = "MULTIPLY"; dm.inputs[1].default_value = 40.0; wl.new(pw2.outputs[0], dm.inputs[0])
disc = wn.new("ShaderNodeMix"); disc.data_type = "RGBA"; disc.blend_type = "ADD"; disc.inputs["B"].default_value = (*hexc("#FFE6B8"), 1)
wl.new(dm.outputs[0], disc.inputs["Factor"])
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.7
wl.new(glow.outputs["Result"], disc.inputs["A"]); wl.new(disc.outputs["Result"], bg.inputs["Color"])
vol = wn.new("ShaderNodeVolumePrincipled")
vol.inputs["Density"].default_value = 0.0035
vol.inputs["Color"].default_value = (*hexc("#FFE2C4"), 1)
vol.inputs["Anisotropy"].default_value = 0.55
wo = wn.new("ShaderNodeOutputWorld")
wl.new(bg.outputs[0], wo.inputs["Surface"])
wn.remove(vol)
# haze lives in a big box (a world volume in EEVEE Next would swallow the sky and the sun)
bpy.ops.mesh.primitive_cube_add(size=1, location=(-40, 40, 22)); fog = bpy.context.object; fog.name = "HazeBox"
fog.scale = (420, 420, 48)
fm = bpy.data.materials.new("Haze"); fm.use_nodes = True; fnn = fm.node_tree.nodes; fnn.clear()
fv = fnn.new("ShaderNodeVolumePrincipled"); fv.inputs["Density"].default_value = 0.0028
fv.inputs["Color"].default_value = (*hexc("#FFE2C4"), 1); fv.inputs["Anisotropy"].default_value = 0.55
fo_ = fnn.new("ShaderNodeOutputMaterial"); fm.node_tree.links.new(fv.outputs[0], fo_.inputs["Volume"])
fog.data.materials.append(fm); fog.visible_shadow = False

# sun
sun_d = bpy.data.lights.new("Sun", "SUN")
sun_d.energy = 6.0; sun_d.specular_factor = 0.45; sun_d.color = hexc("#FFC488"); sun_d.angle = math.radians(0.9); sun_d.use_shadow_jitter = True; sun_d.shadow_jitter_overblur = 0.1
sun = link(bpy.data.objects.new("Sun", sun_d))
sun.rotation_euler = SUN_DIR.to_track_quat("Z", "Y").to_euler()
if A["fill"] == "1":                                   # kit idea: cool shadowless fill from the far side -> violet shade
    sunaim.cool_fill(link, SUN_DIR, energy=1.0)

# ------------------------------------------------------------------ materials
def stone_floor():
    """Wet rectangular flagstones: per-slab colour, thin grout, big glossy puddles."""
    m = bpy.data.materials.new("WetStone"); m.use_nodes = True
    n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    br = n.new("ShaderNodeTexBrick"); br.offset = 0.42; br.offset_frequency = 1; br.squash = 0.75; br.squash_frequency = 3
    br.inputs["Color1"].default_value = (*hexc("#B49A84"), 1); br.inputs["Color2"].default_value = (*hexc("#D0B8A0"), 1)
    br.inputs["Mortar"].default_value = (*hexc("#7A6252"), 1)
    br.inputs["Scale"].default_value = 0.8; br.inputs["Mortar Size"].default_value = 0.014; br.inputs["Mortar Smooth"].default_value = 0.3
    br.inputs["Bias"].default_value = 0.0; br.inputs["Brick Width"].default_value = 1.35; br.inputs["Row Height"].default_value = 0.85
    l.new(tc.outputs["Object"], br.inputs["Vector"])
    noi = n.new("ShaderNodeTexNoise"); noi.inputs["Scale"].default_value = 7.0; noi.inputs["Detail"].default_value = 6
    l.new(tc.outputs["Object"], noi.inputs["Vector"])
    grain = n.new("ShaderNodeMix"); grain.data_type = "RGBA"; grain.blend_type = "OVERLAY"; grain.inputs["Factor"].default_value = 0.35
    l.new(br.outputs["Color"], grain.inputs["A"]); l.new(noi.outputs["Color"], grain.inputs["B"])
    pn = n.new("ShaderNodeTexNoise"); pn.inputs["Scale"].default_value = 0.14; pn.inputs["Detail"].default_value = 3
    l.new(tc.outputs["Object"], pn.inputs["Vector"])
    pr = n.new("ShaderNodeMapRange"); pr.inputs[1].default_value, pr.inputs[2].default_value = 0.50, 0.545
    l.new(pn.outputs["Fac"], pr.inputs[0])
    dark = n.new("ShaderNodeMix"); dark.data_type = "RGBA"; dark.blend_type = "MULTIPLY"
    dark.inputs["B"].default_value = (0.62, 0.56, 0.58, 1)
    l.new(grain.outputs["Result"], dark.inputs["A"]); l.new(pr.outputs[0], dark.inputs["Factor"])
    l.new(dark.outputs["Result"], b.inputs["Base Color"])
    rough = n.new("ShaderNodeMapRange"); rough.inputs[3].default_value, rough.inputs[4].default_value = 0.42, 0.025
    l.new(pr.outputs[0], rough.inputs[0])
    gr = n.new("ShaderNodeMath"); gr.operation = "MULTIPLY"; gr.inputs[1].default_value = 0.45
    l.new(br.outputs["Fac"], gr.inputs[0])
    rg = n.new("ShaderNodeMath"); rg.operation = "MAXIMUM"; l.new(rough.outputs[0], rg.inputs[0]); l.new(gr.outputs[0], rg.inputs[1])
    l.new(rg.outputs[0], b.inputs["Roughness"])
    inv = n.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0; l.new(br.outputs["Fac"], inv.inputs[1])
    pinv = n.new("ShaderNodeMath"); pinv.operation = "SUBTRACT"; pinv.inputs[0].default_value = 1.0; l.new(pr.outputs[0], pinv.inputs[1])
    bh = n.new("ShaderNodeMath"); bh.operation = "MULTIPLY"; l.new(inv.outputs[0], bh.inputs[0]); l.new(pinv.outputs[0], bh.inputs[1])
    bh2 = n.new("ShaderNodeMath"); bh2.operation = "ADD"; l.new(bh.outputs[0], bh2.inputs[0]); l.new(pr.outputs[0], bh2.inputs[1])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3
    l.new(bh2.outputs[0], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return m

def plaster(name, h, var=0.12):
    m = new_mat(name, hexc(h), 0.75); n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); noi = n.new("ShaderNodeTexNoise"); noi.inputs["Scale"].default_value = 2.5; noi.inputs["Detail"].default_value = 8
    l.new(tc.outputs["Object"], noi.inputs["Vector"])
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs["Factor"].default_value = var
    mx.inputs["A"].default_value = (*hexc(h), 1); l.new(noi.outputs["Color"], mx.inputs["B"]); l.new(mx.outputs["Result"], b.inputs["Base Color"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08; l.new(noi.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return m

def tiles(name, h1, h2):
    m = new_mat(name, hexc(h1), 0.55); n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); br = n.new("ShaderNodeTexBrick")
    br.inputs["Color1"].default_value = (*hexc(h1), 1); br.inputs["Color2"].default_value = (*hexc(h2), 1)
    br.inputs["Mortar"].default_value = (*[c * 0.45 for c in hexc(h1)], 1)
    br.inputs["Scale"].default_value = 3.2; br.inputs["Mortar Size"].default_value = 0.025; br.offset = 0.5
    br.inputs["Brick Width"].default_value = 0.45; br.inputs["Row Height"].default_value = 0.22
    l.new(tc.outputs["Object"], br.inputs["Vector"]); l.new(br.outputs["Color"], b.inputs["Base Color"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.5; l.new(br.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return m

M_FLOOR = stone_floor()
M_WALLS = [plaster("Plaster_cream", "#F1DDBB"), plaster("Plaster_peach", "#EFB98F"), plaster("Plaster_teal", "#8FC3B9"),
           plaster("Plaster_rose", "#E7A3A0"), plaster("Plaster_sand", "#E6CB8E"), plaster("Plaster_sky", "#A9C4E0")]
M_ROOFS = [tiles("Roof_terra", "#C1502E", "#A8432A"), tiles("Roof_red", "#B23A2F", "#962F28"), tiles("Roof_slate", "#5B6478", "#4D5466")]
M_WOOD = new_mat("Wood", hexc("#6B4128"), 0.6)
M_GLASS = new_mat("GlassDark", hexc("#1E2B40"), 0.08)
M_LIT = new_mat("GlassLit", hexc("#FFB45A"), 0.3, hexc("#FFB45A"), 2.2)
M_SHUT = [new_mat("Shutter_green", hexc("#3F7F5A"), 0.6), new_mat("Shutter_blue", hexc("#3E6AA0"), 0.6), new_mat("Shutter_red", hexc("#A8453C"), 0.6)]
M_TRIM = plaster("StoneTrim", "#D9CBB4", 0.2)
M_IRON = new_mat("Iron", hexc("#25262C"), 0.45, metal=0.6)
M_LANTERN = new_mat("Lantern", hexc("#FFD38A"), 0.3, hexc("#FFB866"), 9.0)

# ------------------------------------------------------------------ ground
bpy.ops.mesh.primitive_plane_add(size=1); fl = bpy.context.object; fl.name = "PlazaFloor"
fl.scale = (30, 44, 1); fl.location = (6.0, 0, 0); fl.data.materials.append(M_FLOOR)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

# valley beyond the left parapet
bpy.ops.mesh.primitive_grid_add(x_subdivisions=120, y_subdivisions=120, size=1); vl = bpy.context.object; vl.name = "Valley"
vl.scale = (300, 420, 1); vl.location = (-160, 40, -6)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
tex = bpy.data.textures.new("hills", "CLOUDS"); tex.noise_scale = 60; tex.noise_depth = 2
d = vl.modifiers.new("disp", "DISPLACE"); d.texture = tex; d.strength = 14; d.mid_level = 0.3; d.texture_coords = "GLOBAL"
vm = new_mat("Meadow", hexc("#9DAA4E"), 0.85); n, l = nodes(vm); b = n["Principled BSDF"]
tcn = n.new("ShaderNodeTexCoord"); nn = n.new("ShaderNodeTexNoise"); nn.inputs["Scale"].default_value = 0.04
l.new(tcn.outputs["Object"], nn.inputs["Vector"]); rr = n.new("ShaderNodeValToRGB")
rr.color_ramp.elements[0].color = (*hexc("#7F9A45"), 1); rr.color_ramp.elements[1].color = (*hexc("#D9B65A"), 1)
l.new(nn.outputs["Fac"], rr.inputs[0]); l.new(rr.outputs[0], b.inputs["Base Color"])
vl.data.materials.append(vm)
for p in vl.data.polygons:
    p.use_smooth = True

# parapet + retaining wall on the left edge of the plaza
bm = bmesh.new()
bm_box(bm, (-9.0, 0, -3.0), (0.8, 44, 6.0), 0)
bm_box(bm, (-9.0, 0, 0.45), (0.7, 44, 0.9), 0)
bm_box(bm, (-9.0, 0, 0.95), (0.9, 44, 0.12), 1)
for y in range(-21, 22, 3):
    bm_box(bm, (-9.0, y, 0.55), (0.95, 0.5, 1.1), 1)
bevel(obj_from_bm("Parapet", bm, [plaster("ParapetStone", "#BBA58E", 0.2), M_TRIM]), 0.04)

# ------------------------------------------------------------------ houses
def house(name, x, y, rot, w, d, h, wall, roof, shutter, lit_p=0.25, door=True):
    bm = bmesh.new()
    bm_box(bm, (0, 0, h / 2), (w, d, h), 0)
    rh = d * 0.42; ov = 0.35
    # roof prism along X
    vs = [bm.verts.new(v) for v in ((-w / 2 - ov, -d / 2 - ov, h), (w / 2 + ov, -d / 2 - ov, h), (w / 2 + ov, d / 2 + ov, h),
                                    (-w / 2 - ov, d / 2 + ov, h), (-w / 2 - ov, 0, h + rh + 0.1), (w / 2 + ov, 0, h + rh + 0.1))]
    for idx, mi in (((0, 1, 5, 4), 1), ((2, 3, 4, 5), 1), ((0, 4, 3), 0), ((1, 2, 5), 0), ((0, 3, 2, 1), 1)):
        f = bm.faces.new([vs[i] for i in idx]); f.material_index = mi
    # gable filler (wall colour) under the roof ends
    gv = [bm.verts.new(v) for v in ((-w / 2, -d / 2, h), (-w / 2, d / 2, h), (-w / 2, 0, h + rh - 0.05))]
    bm.faces.new(gv).material_index = 0
    gv = [bm.verts.new(v) for v in ((w / 2, -d / 2, h), (w / 2, d / 2, h), (w / 2, 0, h + rh - 0.05))]
    bm.faces.new(gv).material_index = 0
    # string course + base plinth
    bm_box(bm, (0, -d / 2 - 0.04, 0.3), (w + 0.04, 0.1, 0.6), 5)
    floors = max(1, int((h - 0.6) / 2.6))
    cols = max(1, int(w / 2.1))
    for fi in range(floors):
        zc = 1.6 + fi * 2.6
        if fi > 0:
            bm_box(bm, (0, -d / 2 - 0.05, zc - 1.0), (w + 0.06, 0.12, 0.14), 5)
        for ci in range(cols):
            xc = -w / 2 + (ci + 0.5) * w / cols
            if fi == 0 and door and ci == cols // 2:
                bm_box(bm, (xc, -d / 2 - 0.05, 1.15), (1.0, 0.12, 2.3), 2)   # door face 2 cm proud of the plinth (was coplanar: z-fighting)
                bm_box(bm, (xc, -d / 2 - 0.05, 2.4), (1.3, 0.14, 0.18), 5)
                continue
            lit = random.random() < lit_p
            bm_box(bm, (xc, -d / 2 - 0.02, zc), (0.95, 0.1, 1.25), 5)          # stone frame
            bm_box(bm, (xc, -d / 2 - 0.06, zc), (0.72, 0.06, 1.0), 4 if lit else 3)
            bm_box(bm, (xc, -d / 2 - 0.09, zc), (0.06, 0.04, 1.0), 2)          # mullion
            bm_box(bm, (xc, -d / 2 - 0.09, zc + 0.1), (0.72, 0.04, 0.05), 2)
            bm_box(bm, (xc, -d / 2 - 0.12, zc - 0.62), (1.0, 0.28, 0.07), 5)   # sill
            for s in (-1, 1):
                bm_box(bm, (xc + s * 0.66, -d / 2 - 0.1, zc), (0.36, 0.05, 1.12), 6)
            if fi > 0 and random.random() < 0.35:                                 # flower box
                bm_box(bm, (xc, -d / 2 - 0.3, zc - 0.55), (0.9, 0.3, 0.25), 2)
                for k in range(5):
                    bm_box(bm, (xc - 0.36 + k * 0.18, -d / 2 - 0.3, zc - 0.36), (0.14, 0.14, 0.14), 7)
    ob = obj_from_bm(name, bm, [wall, roof, M_WOOD, M_GLASS, M_LIT, M_TRIM, shutter, FLOWERS])
    ob.location = (x, y, 0); ob.rotation_euler = (0, 0, rot)
    return bevel(ob, 0.035)

FLOWERS = new_mat("Flowers", hexc("#E8467A"), 0.6, hexc("#E8467A"), 0.3)
rows = []
# back row (+Y), facing -Y (toward the start camera)
x = -8.0
while x < 20:
    w_ = random.uniform(4.0, 6.0); h_ = random.choice([6.4, 7.0, 9.6])
    rows.append(("B%d" % len(rows), x + w_ / 2, 11.5 + random.uniform(-0.4, 0.4), 0.0, w_, 6, h_)); x += w_ + 0.05
# right row (+X), facing -X
y = -14.0
while y < 9:
    w_ = random.uniform(4.0, 6.0); h_ = random.choice([6.4, 7.0, 9.6])
    rows.append(("R%d" % len(rows), 13.5 + random.uniform(-0.4, 0.4), y + w_ / 2, -math.pi / 2, w_, 6, h_)); y += w_ + 0.05
# front row (-Y), facing +Y
x = -8.0
while x < 20:
    w_ = random.uniform(4.0, 6.0); h_ = random.choice([6.4, 7.0])
    rows.append(("F%d" % len(rows), x + w_ / 2, -16.5, math.pi, w_, 6, h_)); x += w_ + 0.05
for i, (nm, hx, hy, r, w_, d_, h_) in enumerate(rows):
    house(nm, hx, hy, r, w_, d_, h_, M_WALLS[i % len(M_WALLS)], M_ROOFS[(i * 7) % 3 if i % 4 else 2], M_SHUT[i % 3])

# far roofline behind the back row
for i in range(14):
    house("Far%d" % i, -6 + i * 3.6, 22 + random.uniform(-2, 3), random.uniform(-0.15, 0.15), 3.4, 5, random.choice([8, 10, 12]),
          M_WALLS[(i + 2) % 6], M_ROOFS[i % 3], M_SHUT[i % 3], lit_p=0.15, door=False)

# bell tower (landmark)
bm = bmesh.new()
bm_box(bm, (0, 0, 8), (4.2, 4.2, 16), 0)
bm_box(bm, (0, 0, 16.2), (4.8, 4.8, 0.4), 1)
bm_box(bm, (0, 0, 17.6), (3.8, 3.8, 2.6), 0)
for s in (-1, 1):
    for ax in (0, 1):
        c = [0, 0, 17.7]; c[ax] = s * 1.92; sz = [1.4, 1.4, 1.9]; sz[ax] = 0.1
        bm_box(bm, tuple(c), tuple(sz), 2)
bm_box(bm, (0, 0, 19.05), (4.4, 4.4, 0.3), 1)
pv = [bm.verts.new(v) for v in ((-2.3, -2.3, 19.2), (2.3, -2.3, 19.2), (2.3, 2.3, 19.2), (-2.3, 2.3, 19.2), (0, 0, 24.5))]
for idx in ((0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)):
    bm.faces.new([pv[i] for i in idx]).material_index = 3
tower = bevel(obj_from_bm("Tower", bm, [M_WALLS[0], M_TRIM, M_GLASS, M_ROOFS[2]]), 0.05)
tower.location = (5.5, 17.5, 0)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.25, depth=0.15, location=(5.5, 15.33, 12.8), rotation=(math.pi / 2, 0, 0))
clock = bpy.context.object; clock.data.materials.append(new_mat("Clock", hexc("#FFF1D6"), 0.4, hexc("#FFE2B0"), 0.6))
for a, ln in ((math.radians(60), 0.65), (math.radians(-80), 0.95)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(5.5 + math.sin(a) * ln / 2, 15.24, 12.8 + math.cos(a) * ln / 2), rotation=(0, a, 0))
    hand = bpy.context.object; hand.scale = (0.08, 0.04, ln); hand.data.materials.append(M_IRON)

# ------------------------------------------------------------------ trees
LEAF_MATS = []
for h in ("#E8742A", "#F2A73A", "#D9472B", "#F0C043"):
    m = new_mat("Leaves" + h, hexc(h), 0.7); n, l = nodes(m); b = n["Principled BSDF"]
    b.inputs["Subsurface Weight"].default_value = 0.25; b.inputs["Subsurface Radius"].default_value = (0.4, 0.2, 0.1)
    tcn = n.new("ShaderNodeTexCoord"); nn = n.new("ShaderNodeTexNoise"); nn.inputs["Scale"].default_value = 1.6
    l.new(tcn.outputs["Object"], nn.inputs["Vector"])
    mx_ = n.new("ShaderNodeMix"); mx_.data_type = "RGBA"; mx_.blend_type = "OVERLAY"; mx_.inputs["Factor"].default_value = 0.5
    mx_.inputs["A"].default_value = (*hexc(h), 1); l.new(nn.outputs["Color"], mx_.inputs["B"]); l.new(mx_.outputs["Result"], b.inputs["Base Color"])
    LEAF_MATS.append(m)
M_BARK = new_mat("Bark", hexc("#5A3A2A"), 0.85)
TREE_TEX = bpy.data.textures.new("blob", "CLOUDS"); TREE_TEX.noise_scale = 0.55

def tree(x, y, s=1.0, mi=None, z=0.0):
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.28 * s, radius2=0.14 * s, depth=3.2 * s, location=(x, y, z + 1.6 * s))
    tr = bpy.context.object; tr.data.materials.append(M_BARK)
    mat = LEAF_MATS[mi if mi is not None else random.randrange(4)]
    for k in range(random.randint(6, 9)):
        a = random.uniform(0, 2 * math.pi); r = random.uniform(0.3, 1.2) * s
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=random.uniform(0.9, 1.4) * s,
                                              location=(x + math.cos(a) * r, y + math.sin(a) * r, z + (3.4 + random.uniform(-0.3, 1.1)) * s))
        bl = bpy.context.object; bl.data.materials.append(mat); bl.scale.z = 0.85
        md = bl.modifiers.new("d", "DISPLACE"); md.texture = TREE_TEX; md.strength = 0.35 * s; md.texture_coords = "GLOBAL"
        bpy.ops.object.shade_smooth()

for (tx, ty) in ((-10.6, -15.5), (-10.4, 0.9), (-11.0, 6.3), (-10.5, 11.8), (-12.5, -20.0), (-12.0, 16.5)):  # gaps keep the hero spot sunlit
    tree(tx, ty, random.uniform(1.15, 1.45), z=-0.2)
for (tx, ty) in ((9.5, 6.5), (-5.5, 8.2), (9.6, -10.5)):
    tree(tx, ty, random.uniform(0.95, 1.15))
for i in range(70):                                    # valley trees
    tree(random.uniform(-30, -130), random.uniform(-60, 90), random.uniform(1.2, 2.2), z=-6 + random.uniform(-1, 4))

# ------------------------------------------------------------------ mountains + clouds
M_MTN = new_mat("Mountain", hexc("#8C86B6"), 0.9)
for (mx_, my_, r_, h_) in ((-260, -60, 90, 55), (-300, 30, 120, 75), (-230, 110, 80, 48), (-90, 330, 120, 70), (40, 360, 140, 85), (-340, -150, 110, 60)):
    bpy.ops.mesh.primitive_cone_add(vertices=9, radius1=r_, radius2=r_ * 0.08, depth=h_ * 2, location=(mx_, my_, -10 + h_ * 0.6))
    o = bpy.context.object; o.data.materials.append(M_MTN); o.rotation_euler.z = random.uniform(0, 1)
M_CLOUD = new_mat("Cloud", hexc("#FFF0E0"), 1.0, hexc("#FFD9B8"), 0.9)
def cloud(c, s):
    for k in range(9):
        off = Vector((random.uniform(-1.6, 1.6), random.uniform(-0.6, 0.6), random.uniform(0, 0.7))) * s
        rr_ = random.uniform(0.6, 1.0) * s
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=rr_, location=Vector(c) + off)
        o = bpy.context.object; o.scale.z = 0.62; o.data.materials.append(M_CLOUD); bpy.ops.object.shade_smooth()
        o.visible_shadow = False
for c, s in (((-160, 40, 48), 16), ((-140, -40, 62), 13), ((-60, 190, 60), 18), ((60, 200, 72), 15), ((-180, 120, 80), 14),
             ((10, 160, 40), 9), ((-120, -110, 36), 12), ((130, 150, 55), 12)):
    cloud(c, s)

# ------------------------------------------------------------------ props: lamps, barrels, bunting, leaves
def lamp(x, y):
    bm = bmesh.new()
    bm_box(bm, (0, 0, 1.6), (0.11, 0.11, 3.2), 0); bm_box(bm, (0, 0, 0.15), (0.35, 0.35, 0.3), 0)
    bm_box(bm, (0, 0, 3.55), (0.42, 0.42, 0.06), 0); bm_box(bm, (0, 0, 3.25), (0.36, 0.36, 0.05), 0)
    bm_box(bm, (0, 0, 3.4), (0.3, 0.3, 0.28), 1)
    o = bevel(obj_from_bm("Lamp", bm, [M_IRON, M_LANTERN]), 0.015); o.location = (x, y, 0)
    ld = bpy.data.lights.new("LampLight", "POINT"); ld.energy = 60; ld.color = hexc("#FFB466"); ld.shadow_soft_size = 0.15
    lo = link(bpy.data.objects.new("LampLight", ld)); lo.location = (x, y, 3.4)
for (x, y) in ((3.2, 2.6), (-4.0, 4.0), (2.8, -5.2), (-6.5, -6.5)):
    lamp(x, y)

M_BARREL = new_mat("BarrelWood", hexc("#8A5A34"), 0.55)
def barrel(x, y, r=0.32, h=0.9):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=h, location=(x, y, h / 2))
    o = bpy.context.object; o.data.materials.append(M_BARREL); bevel(o, 0.03)
    for z in (0.15, h - 0.15):
        bpy.ops.mesh.primitive_torus_add(major_radius=r + 0.005, minor_radius=0.02, location=(x, y, z))
        bpy.context.object.data.materials.append(M_IRON)
barrel(-2.45, -6.1); barrel(-2.95, -5.55, 0.3, 0.85); barrel(1.35, -6.4)
bm = bmesh.new(); bm_box(bm, (0, 0, 0.3), (0.7, 0.6, 0.6), 0); bm_box(bm, (0.05, 0.02, 0.78), (0.5, 0.45, 0.36), 0)
cr_ = bevel(obj_from_bm("Crates", bm, [M_WOOD]), 0.03); cr_.location = (-2.6, -4.9, 0); cr_.rotation_euler.z = 0.3

FLAG_MATS = [new_mat("Flag" + h, hexc(h), 0.6) for h in ("#E04B3A", "#F2C14B", "#3E8FD0", "#F4F1E8", "#3FA56B")]
def bunting(p0, p1, n=22, sag=0.9):
    p0, p1 = Vector(p0), Vector(p1)
    bm = bmesh.new(); pts = []
    for i in range(n + 1):
        t = i / n; p = p0.lerp(p1, t); p.z -= sag * 4 * t * (1 - t); pts.append(p)
    for i in range(n):
        a, b_ = pts[i], pts[i + 1]; mid = (a + b_) / 2
        v = [bm.verts.new(a.lerp(b_, 0.1)), bm.verts.new(a.lerp(b_, 0.9)), bm.verts.new(mid - Vector((0, 0, 0.42)))]
        bm.faces.new(v).material_index = i % len(FLAG_MATS)
    o = obj_from_bm("Bunting", bm, FLAG_MATS)
    cu = bpy.data.curves.new("rope", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.012
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (*p, 1)
    ro = link(bpy.data.objects.new("Rope", cu)); ro.data.materials.append(M_IRON)
bunting((-8.6, 6.0, 5.2), (13.0, 2.0, 5.6))
bunting((-8.6, -2.0, 4.9), (13.0, 9.0, 6.0), 26, 1.1)
bunting((-8.6, -11.0, 5.0), (13.0, -6.0, 5.4), 24, 1.0)

M_LEAF = [new_mat("Leaf" + h, hexc(h), 0.5) for h in ("#E8742A", "#D9472B", "#F2A73A", "#F0C043")]
def leaf_mesh():
    bm = bmesh.new()
    v = [bm.verts.new(p) for p in ((0, -0.07, 0), (0.035, 0, 0), (0, 0.07, 0), (-0.035, 0, 0))]
    bm.faces.new(v); me = bpy.data.meshes.new("leaf"); bm.to_mesh(me); bm.free(); return me
LM = leaf_mesh()
for i in range(160):                                   # leaves lying on the floor
    o = link(bpy.data.objects.new("FloorLeaf", LM.copy())); o.data.materials.append(random.choice(M_LEAF))
    o.location = (random.uniform(-8.5, 12), random.uniform(-14, 10), 0.004); o.rotation_euler.z = random.uniform(0, 6.3)
    o.scale = (1.4,) * 3
for i in range(46):                                    # falling leaves (keyed every 0.25 s)
    o = link(bpy.data.objects.new("FallLeaf", LM)); o.data.materials.append(random.choice(M_LEAF)); o.scale = (1.5,) * 3
    x0, y0, z0 = random.uniform(-4.5, 5.5), random.uniform(-8.0, 4.0), random.uniform(1.6, 6.5)
    fall, ph, wv = random.uniform(0.35, 0.7), random.uniform(0, 6.3), random.uniform(1.4, 2.6)
    dx = random.uniform(0.25, 0.6)
    t = -0.5
    while t <= DUR + 0.5:
        z = max(0.01, z0 - fall * (t + 0.5))
        o.location = (x0 + dx * t + 0.35 * math.sin(wv * t + ph), y0 + 0.25 * math.cos(wv * 0.8 * t + ph), z)
        o.rotation_euler = (1.2 * math.sin(wv * t + ph), 0.9 * math.cos(wv * t), ph + 1.5 * t)
        o.keyframe_insert("location", frame=F(t)); o.keyframe_insert("rotation_euler", frame=F(t))
        t += 0.25

# planar reflection probe over the plaza floor
bpy.ops.object.lightprobe_add(type="PLANE", location=(6, 0, 0.002))
pp = bpy.context.object; pp.scale = (16, 22, 1)

# ------------------------------------------------------------------ camera rig
cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 26; cam_d.sensor_width = 36; cam_d.clip_start = 0.05; cam_d.clip_end = 2000
cam = link(bpy.data.objects.new("Cam", cam_d)); sc.camera = cam
tgt = link(bpy.data.objects.new("CamTarget", None))
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
focus = link(bpy.data.objects.new("Focus", None)); focus.location = (0, 0, 1.35)
cam_d.dof.use_dof = True; cam_d.dof.focus_object = focus; cam_d.dof.aperture_fstop = 1.8

def orbit(phi_deg, r, z):
    p = math.radians(phi_deg); return (r * math.cos(p), r * math.sin(p), z)

CAM_KEYS = [  # (time s, camera position, look-at point)  - a key before 0 and after the end keeps it moving
    (-0.6, (-1.55, -7.4, 0.42), (0.12, 0.0, 1.05)),
    (0.00, (-1.25, -6.00, 0.55), (0.05, 0.0, 1.10)),
    (1.95, (-0.62, -3.35, 1.00), (0.0, 0.0, 1.28)),
    (2.40, (-0.28, -2.05, 1.40), (0.0, 0.0, 1.50)),
    (3.55, (-0.10, -1.90, 1.45), (0.02, 0.0, 1.52)),
    (3.82, orbit(-62, 2.25, 1.40), (0.0, 0.0, 1.50)),
    (4.02, orbit(-15, 2.65, 1.32), (-0.2, -0.1, 1.52)),
    (4.25, orbit(26, 2.95, 1.22), (-0.4, -0.25, 1.55)),
    (6.00, orbit(36, 4.20, 2.35), (-1.6, -1.0, 1.85)),
    (6.60, orbit(38, 4.60, 2.70), (-1.9, -1.2, 1.95)),
]
LENS_KEYS = ((-0.6, 25), (0.0, 25), (1.95, 27), (2.40, 31), (3.55, 32), (4.25, 26), (6.6, 26))
mover = cam
if A["cam"] == "kit":
    # the kit's three camera ideas on OUR engine (comparison render only): auto-framing, rhythm rules, handheld wobble
    from skill import camkit
    def fs(size, yaw, lens, **kw): return camkit.frame_shot(size=size, yaw=yaw, lens=lens, **kw)
    def hold(k, dt, side=0.0):
        p, g = k; v = Vector(g) - Vector(p); v.z = 0; v.normalize()
        return camkit.drift(k, tuple(v * camkit.RHYTHM["drift"] + Vector((-v.y, v.x, 0)) * side), dt)
    k0 = fs("full", -12, 26); k1 = fs("medium", -6, 28); k2 = fs("close", -3, 32)
    w1 = fs(0.29, 30, 30); w2 = fs(0.25, 80, 28); k3 = fs("medium", 116, 26); k4 = fs("full", 126, 26, height=2.3)
    seq = [(-0.6, hold(k0, -0.6)), (0.0, k0), (0.45, hold(k0, 0.45, 0.01)), (1.20, k1), (1.98, hold(k1, 0.78, -0.01)),
           (2.50, k2), (3.60, hold(k2, 1.10, 0.01)), (3.85, w1), (4.10, w2), (4.35, k3), (5.45, hold(k3, 1.10, -0.01)),
           (6.00, k4), (6.60, hold(k4, 0.6))]
    CAM_KEYS = [(t, k[0], k[1]) for t, k in seq]
    LENS_KEYS = ((-0.6, 26), (0.0, 26), (0.45, 26), (1.20, 28), (1.98, 28), (2.50, 32), (3.60, 32), (3.85, 30), (4.10, 28),
                 (4.35, 26), (6.6, 26))
    rig = link(bpy.data.objects.new("CamRig", None)); mover = rig
    cam.constraints.remove(tc_)
    tc_ = rig.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
    cam.parent = rig
    camkit.wobble(cam, FPS)
for t, p, g in CAM_KEYS:
    key(mover, "location", Vector(p), t); key(tgt, "location", Vector(g), t)
for t, lens in LENS_KEYS:
    cam_d.lens = lens; cam_d.keyframe_insert("lens", frame=F(t))

# ------------------------------------------------------------------ character (2D cut-out cards)
P = json.load(open(os.path.join(CHAR, "parts.json")))["parts"]
# lit-card values (linear colours). key = sun eased toward cream; shade = cool lavender; rim = warm bounce off the ground
CARD_LIT = dict(key=(1.0, 0.90, 0.78), shade=(0.36, 0.38, 0.52), rim=(1.0, 0.58, 0.30), rim_amt=0.35,
                bias=0.08, ramp=(0.35, 0.80), gain=1.2, cast_k=1.3)
CAST_FLOOR = tuple(c * CARD_LIT["cast_k"] for c in CARD_LIT["shade"])   # cast-shade floor stays as before
if A["pop"] == "1":
    # "pop" (measured on the references: faces paper-white, L* 98-100, shade only a thin soft crescent at one edge;
    # ours were L* ~70 because the backlit key left most of the face in lavender shade): a light lavender shade,
    # most of each part on the key side, skin a little brighter than clothes.
    CARD_LIT.update(shade=(0.74, 0.74, 0.88), ramp=(0.02, 0.50), gain=1.35, gain_skin=1.6, rim_amt=0.22)
_mat_cache = {}
def card_mat(name, shadow_only=False):
    k = (name, shadow_only)
    if k in _mat_cache:
        return _mat_cache[k]
    m = bpy.data.materials.new(("SH_" if shadow_only else "C_") + name); m.use_nodes = True
    m.surface_render_method = "DITHERED"; m.use_transparent_shadow = True
    n, l = nodes(m); n.clear()
    img = bpy.data.images.load(os.path.join(CHAR, name + ".png")); img.alpha_mode = "STRAIGHT"
    tx = n.new("ShaderNodeTexImage"); tx.image = img; tx.interpolation = "Cubic"
    tr = n.new("ShaderNodeBsdfTransparent"); mix = n.new("ShaderNodeMixShader"); out = n.new("ShaderNodeOutputMaterial")
    l.new(tx.outputs["Alpha"], mix.inputs[0]); l.new(tr.outputs[0], mix.inputs[1])
    if shadow_only:
        dif = n.new("ShaderNodeBsdfDiffuse"); l.new(dif.outputs[0], mix.inputs[2])
    else:
        # "lit card" (idea from the 3d-cutout-shorts kit, LIGHT.md): a baked dome normal map + the sun's direction give a
        # warm lit side and a cool lavender shade across each part. Computed in the shader (not by real lights) so the
        # sun-facing shadow twin can never split the face. The key comes from the sun's side of the SCREEN: the sun
        # direction projected onto the card plane, plus a small bias toward the lens.
        nname = "head" if name.startswith("face_") else name
        npath = os.path.join(CHAR, nname + "_n.png")
        tint = n.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs["Factor"].default_value = 1.0
        skin = name == "head" or name.startswith("face_")
        em = n.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = CARD_LIT.get("gain_skin" if skin else "gain", CARD_LIT["gain"])
        l.new(tx.outputs["Color"], tint.inputs["A"]); l.new(tint.outputs["Result"], em.inputs["Color"]); l.new(em.outputs[0], mix.inputs[2])
        if not os.path.exists(npath):                      # effects (sweat, shock lines): flat, in the key colour
            tint.inputs["B"].default_value = (*CARD_LIT["key"], 1)
        else:
            nim = bpy.data.images.load(npath); nim.colorspace_settings.name = "Non-Color"
            ntx = n.new("ShaderNodeTexImage"); ntx.image = nim; ntx.interpolation = "Cubic"
            nm = n.new("ShaderNodeNormalMap"); nm.space = "TANGENT"
            l.new(ntx.outputs["Color"], nm.inputs["Color"])
            geo = n.new("ShaderNodeNewGeometry")
            def vm(op, a=None, b=None, sc=None):
                v = n.new("ShaderNodeVectorMath"); v.operation = op
                if a is not None: (l.new(a, v.inputs[0]) if not isinstance(a, tuple) else setattr(v.inputs[0], "default_value", a))
                if b is not None: (l.new(b, v.inputs[1]) if not isinstance(b, tuple) else setattr(v.inputs[1], "default_value", b))
                if sc is not None: (l.new(sc, v.inputs[3]) if not isinstance(sc, float) else setattr(v.inputs[3], "default_value", sc))
                return v
            ng = geo.outputs["True Normal"]
            S = tuple(SUN_DIR)
            sd = vm("DOT_PRODUCT", S, ng)                                   # S.n
            sn = vm("SCALE", ng, None, sd.outputs["Value"])                 # (S.n) n
            sp = vm("SUBTRACT", S, sn.outputs[0])                           # S on the card plane
            spn = vm("NORMALIZE", sp.outputs[0])
            b = CARD_LIT["bias"]
            k1 = vm("SCALE", spn.outputs[0], None, float(math.sqrt(1 - b * b)))
            k2 = vm("SCALE", ng, None, float(b))
            key = vm("ADD", k1.outputs[0], k2.outputs[0])
            nd = vm("DOT_PRODUCT", nm.outputs["Normal"], key.outputs[0])
            half = n.new("ShaderNodeMath"); half.operation = "MULTIPLY_ADD"
            l.new(nd.outputs["Value"], half.inputs[0]); half.inputs[1].default_value = 0.5; half.inputs[2].default_value = 0.5
            ramp = n.new("ShaderNodeMapRange"); ramp.interpolation_type = "SMOOTHSTEP"
            l.new(half.outputs[0], ramp.inputs["Value"]); ramp.inputs["From Min"].default_value = CARD_LIT["ramp"][0]; ramp.inputs["From Max"].default_value = CARD_LIT["ramp"][1]
            L = n.new("ShaderNodeMix"); L.data_type = "RGBA"
            l.new(ramp.outputs["Result"], L.inputs["Factor"])
            L.inputs["A"].default_value = (*CARD_LIT["shade"], 1); L.inputs["B"].default_value = (*CARD_LIT["key"], 1)
            # warm bounce rim on the shaded edges: edge = (1 - N.n)^1.5, only where the part is in shade
            en = vm("DOT_PRODUCT", nm.outputs["Normal"], ng)
            e1 = n.new("ShaderNodeMath"); e1.operation = "SUBTRACT"; e1.inputs[0].default_value = 1.0; l.new(en.outputs["Value"], e1.inputs[1]); e1.use_clamp = True
            e2 = n.new("ShaderNodeMath"); e2.operation = "POWER"; l.new(e1.outputs[0], e2.inputs[0]); e2.inputs[1].default_value = 1.5
            inv = n.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0; l.new(ramp.outputs["Result"], inv.inputs[1])
            e3 = n.new("ShaderNodeMath"); e3.operation = "MULTIPLY"; l.new(e2.outputs[0], e3.inputs[0]); l.new(inv.outputs[0], e3.inputs[1])
            e4 = n.new("ShaderNodeMath"); e4.operation = "MULTIPLY"; l.new(e3.outputs[0], e4.inputs[0]); e4.inputs[1].default_value = CARD_LIT["rim_amt"]
            rim = n.new("ShaderNodeMix"); rim.data_type = "RGBA"; rim.blend_type = "ADD"
            l.new(e4.outputs[0], rim.inputs["Factor"]); l.new(L.outputs["Result"], rim.inputs["A"]); rim.inputs["B"].default_value = (*CARD_LIT["rim"], 1)
            # cast shade (skill/shade.py bakes the object property "cast"): in shadow the card goes down to
            # min(L, CAST_K * shade), never darker, so a face in a tree's shadow still reads
            at = n.new("ShaderNodeAttribute"); at.attribute_type = "OBJECT"; at.attribute_name = "cast"
            floor_ = n.new("ShaderNodeMix"); floor_.data_type = "RGBA"; floor_.blend_type = "DARKEN"; floor_.inputs["Factor"].default_value = 1.0
            l.new(rim.outputs["Result"], floor_.inputs["A"]); floor_.inputs["B"].default_value = (*CAST_FLOOR, 1)
            cs = n.new("ShaderNodeMix"); cs.data_type = "RGBA"
            l.new(at.outputs["Fac"], cs.inputs["Factor"]); l.new(rim.outputs["Result"], cs.inputs["A"]); l.new(floor_.outputs["Result"], cs.inputs["B"])
            l.new(cs.outputs["Result"], tint.inputs["B"])
    l.new(mix.outputs[0], out.inputs["Surface"])
    _mat_cache[k] = m
    return m

def card(name, parent, at, y_off, shadow_only=False):
    """A flat card in the character's XZ plane, origin at the part's pivot, placed at `at` (x,z) in parent space."""
    x0, x1, z0, z1 = P[name]["rect"]; px, pz = P[name]["pivot"]
    bm = bmesh.new()
    vs = [bm.verts.new((x - px, 0, z - pz)) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))]
    f = bm.faces.new(vs); uv = bm.loops.layers.uv.new()
    for lp, (u, v) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        lp[uv].uv = (u, v)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(card_mat(name, shadow_only))
    o = link(bpy.data.objects.new(("SH_" if shadow_only else "") + name, me)); o.parent = parent
    o.location = (at[0], y_off, at[1])
    if shadow_only and A["debugtwin"] == "1":
        pass
    elif shadow_only:
        o.visible_camera = False; o.visible_diffuse = False; o.visible_glossy = False
        o.visible_transmission = False; o.visible_volume_scatter = False
    else:
        o.visible_shadow = A["cardshadow"] == "1"
    return o

def empty(name, parent=None, loc=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None)); e.parent = parent; e.location = loc; return e

def build_rig(prefix, shadow_only):
    root = empty(prefix + "root")
    bob = empty(prefix + "bob", root)
    body = card("body", bob, (0, 0), 0.0, shadow_only)
    armL = card("arm_L", bob, (-0.135, 1.235), -0.004, shadow_only)
    armR = card("arm_R", bob, (0.135, 1.235), -0.004, shadow_only)
    head_ctrl = empty(prefix + "head_ctrl", bob, (0, -0.007, 1.32))
    head = card("head", head_ctrl, (0, 0), 0.0, shadow_only)
    return dict(root=root, bob=bob, body=body, armL=armL, armR=armR, head_ctrl=head_ctrl, head=head)

R = build_rig("", False)
lt = R["root"].constraints.new("LOCKED_TRACK"); lt.target = cam; lt.track_axis = "TRACK_NEGATIVE_Y"; lt.lock_axis = "LOCK_Z"
FACES = {nm: card(nm, R["head_ctrl"], (0, 0), -0.002) for nm in ("face_neutral", "face_blink", "face_shock", "face_nervous", "face_happy")}
SWEAT = card("sweat", R["head_ctrl"], (0.19, 1.645 - 1.32), -0.004)
LINES = card("shock_lines", R["head_ctrl"], (0.0, 1.535 - 1.32), -0.004)

# shadow twin: same rig, turned to face the sun, invisible to camera, copies the pose
T = build_rig("SH_", True)
sxy = Vector((SUN_DIR.x, SUN_DIR.y)).normalized()
T["root"].rotation_euler.z = math.atan2(sxy.x, -sxy.y)
for k_, kinds in (("bob", ("COPY_LOCATION", "COPY_ROTATION")), ("head_ctrl", ("COPY_LOCATION", "COPY_ROTATION")),
                  ("armL", ("COPY_ROTATION",)), ("armR", ("COPY_ROTATION",)), ("body", ("COPY_SCALE",))):
    for kind in kinds:
        c = T[k_].constraints.new(kind); c.target = R[k_]; c.owner_space = "LOCAL"; c.target_space = "LOCAL"

# breathing + tiny bob (drivers, fps-independent)
w_ = 2 * math.pi / (3.4 * FPS)
for ob, path, idx, expr in ((R["body"], "scale", 2, f"1+0.007*sin(frame*{w_:.6f})"),
                            (R["bob"], "location", 2, f"0.004*sin(frame*{w_:.6f}+0.6)")):
    fc = ob.driver_add(path, idx); fc.driver.type = "SCRIPTED"; fc.driver.expression = expr

# ---- acting (seconds). Face swaps are instant (constant), body moves are eased (bezier).
FACE_TL = [(0.0, "face_neutral"), (0.90, "face_blink"), (0.97, "face_neutral"), (2.00, "face_shock"),
           (3.30, "face_nervous"), (4.30, "face_happy")]
for t, nm in FACE_TL:
    for fname, fo in FACES.items():
        fo.hide_render = fname != nm; fo.keyframe_insert("hide_render", frame=F(t))
for fo in FACES.values():
    set_interp(fo, "CONSTANT")

hc = R["head_ctrl"]
for t, dz, tilt in ((0.0, 0, 0), (1.98, 0, 0), (2.07, 0.032, -0.06), (2.32, 0.010, -0.05), (3.25, 0.008, -0.04),
                    (3.40, 0.0, 0.05), (4.25, 0.0, 0.04), (4.40, 0.012, 0.10), (6.6, 0.006, 0.09)):
    hc.location.z = 1.32 + dz; hc.keyframe_insert("location", index=2, frame=F(t))
    hc.rotation_euler.y = tilt; hc.keyframe_insert("rotation_euler", index=1, frame=F(t))

# arms: rotation about the card's Y axis. Left arm + = outward/up, right arm - = outward/up.
for ob, keys in ((R["armL"], ((0, 0.05), (2.04, 0.05), (2.22, 0.95), (3.3, 0.88), (3.45, 0.35), (4.2, 0.30), (4.45, 0.18), (6.6, 0.16))),
                 (R["armR"], ((0, -0.05), (2.04, -0.05), (2.22, -0.95), (3.3, -0.88), (3.45, -0.35), (4.18, -0.30),
                              (4.27, -0.18), (4.45, -2.35), (4.78, -2.05), (5.10, -2.38), (5.42, -2.05), (5.74, -2.38), (6.06, -2.1), (6.6, -2.3)))):
    for t, a in keys:
        ob.rotation_euler.y = a; ob.keyframe_insert("rotation_euler", index=1, frame=F(t))

# sweat drop: pop in with a small overshoot, slide down, pop out
for t, s, z in ((2.18, 0.0, 1.645), (2.27, 1.18, 1.645), (2.36, 1.0, 1.640), (3.85, 1.0, 1.525), (3.95, 0.0, 1.52)):
    SWEAT.scale = (s, s, s); SWEAT.keyframe_insert("scale", frame=F(t))
    SWEAT.location.z = z - 1.32; SWEAT.keyframe_insert("location", index=2, frame=F(t))
for t, s in ((1.99, 0.0), (2.05, 1.12), (2.12, 1.0), (2.70, 1.0), (2.80, 0.0)):
    LINES.scale = (s, s, s); LINES.keyframe_insert("scale", frame=F(t))

# ------------------------------------------------------------------ kit demo (feature showcase only; the sample keeps its acting)
if A["demo"] == "kit":
    from skill import poses, fx, models
    for ob in (R["armL"], R["armR"], R["head_ctrl"]):                      # replace the arm/tilt acting with a pose tour
        for fc in list(ob.animation_data.action.fcurves):
            if fc.data_path == "rotation_euler":
                ob.animation_data.action.fcurves.remove(fc)
    for t, nm in ((0.0, "stand"), (0.55, "stand"), (0.85, "point"), (1.55, "point"), (1.80, "hold"), (1.98, "hold"),
                  (2.10, "raise"), (2.85, "raise"), (3.05, "shrug"), (3.55, "shrug"), (3.75, "facepalm"), (4.20, "facepalm"),
                  (4.40, "cheer"), (5.00, "cheer"), (5.20, "wave")):
        poses.key_pose(R, t, nm, F)
    poses.wave(R, 5.35, 6.6, F)
    _glb = os.path.join(ROOT, "assets", "models", "toy.glb")     # drop any downloaded model here (log its credit first)
    if os.path.exists(_glb):
        toy = models.place_model(_glb, height=0.30, turn=90, name="Toy")
    else:                                                          # built-in stand-in: a little toy rocket
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.045, depth=0.20, location=(0, 0, 0.10)); body_ = bpy.context.object
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.045, depth=0.10, location=(0, 0, 0.25)); nose_ = bpy.context.object
        body_.data.materials.append(M_IRON); nose_.data.materials.append(M_IRON)
        toy = link(bpy.data.objects.new("Toy", None)); body_.parent = toy; nose_.parent = toy
    poses.hold(R, toy, "L")                                                # a downloaded model, held in the left mitten
    fx.puff(F, (0, 0, 0), 2.04)        # dust at the feet on the shock jolt
    fx.rings(F, (0, 0, 1.55), 2.02, 2.7, every=0.22, r0=0.32, r1=0.8, life=0.55, face=(-0.25, -1, 0.1))
    fx.falling(F, (0, 0, 4.2), 4.40, n=26, every=0.035, spread=1.4, size=(0.09, 0.015, 0.06), rgb=(0.95, 0.35, 0.55))
    fx.falling(F, (0, 0, 4.4), 4.45, n=22, every=0.04, spread=1.4, size=(0.08, 0.015, 0.06), rgb=(0.3, 0.75, 0.95), seed=8)
    fx.bubbles(F, (0.8, 1.6, 0.6, 1.2, 0.2, 0.9), 3.0, 6.6, n=22, r=0.05, speed=0.45)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.16, depth=0.85, location=(-1.0, 0.9, 0.425))
    bpy.context.object.data.materials.append(M_IRON)
    fx.flame(F, (-1.0, 0.9, 0.85), -0.5, 6.7, length=0.42, r=0.12)

# ------------------------------------------------------------------ kit additions: cast shade on the character, shot checker
if A["demo"] == "shade":       # feature demo only: a tree on the sun line, so its shadow falls on the character
    _hp = Vector((SUN_DIR.x, SUN_DIR.y, 0)).normalized() * 7.0
    tree(_hp.x, _hp.y, 1.0, mi=0)
_twin = [o for o in sc.objects if o.name.startswith("SH_") and o.type == "MESH"]
_leaves = [o for o in sc.objects if o.name.startswith("FallLeaf")]
_vis = [R["head"], R["body"], R["armL"], R["armR"], *FACES.values(), SWEAT, LINES]
shade.bake(sc, R["root"], {"head": [R["head"], *FACES.values()], "body": [R["body"], R["armL"], R["armR"]]},
           SUN_DIR, _twin + _leaves + _vis, F, DUR, FPS)
if A["audit"] == "1":
    audit.run(sc, cam, R["root"], F, [round(0.25 * i, 2) for i in range(int(DUR / 0.25) + 1)], A["out"], _vis + _leaves)

# ------------------------------------------------------------------ compositor: bloom + a touch of saturation
sc.use_nodes = True
nt = sc.node_tree; nt.nodes.clear()
rl = nt.nodes.new("CompositorNodeRLayers"); gl = nt.nodes.new("CompositorNodeGlare"); hs = nt.nodes.new("CompositorNodeHueSat")
co = nt.nodes.new("CompositorNodeComposite")
def setn(node, name, val):
    if name in node.inputs:
        node.inputs[name].default_value = val
    elif hasattr(node, name.lower()):
        setattr(node, name.lower(), val)
gl.glare_type = "BLOOM"
for nm, v in (("Threshold", 1.1), ("Strength", 0.55), ("Size", 0.7), ("Mix", -0.55), ("Quality", "HIGH")):
    try:
        setn(gl, nm, v)
    except Exception as e:
        print("glare", nm, e)
setn(hs, "Saturation", 1.1)
nt.links.new(rl.outputs["Image"], gl.inputs["Image"]); nt.links.new(gl.outputs["Image"], hs.inputs["Image"]); nt.links.new(hs.outputs["Image"], co.inputs["Image"])
if A["pop"] == "1":
    # Character lift (after bloom, so the face never glows and the puddles keep their reflections): on the character's
    # pixels only (cryptomatte, anti-aliased through DOF and motion blur), scale by 1 + POP_K * luminance. AgX squeezes
    # whites (a face needs ~8x linear to read L* 93), so bright skin is lifted to paper-white, while the coat's
    # darker colours move little and the black ink not at all - like a 2D character laid over the 3D world.
    POP_K = float(A.get("popk", 3.4))
    sc.view_layers[0].use_pass_cryptomatte_object = True
    cm = nt.nodes.new("CompositorNodeCryptomatteV2"); cm.source = "RENDER"; cm.scene = sc
    cm.matte_id = ",".join(o.name for o in _vis)
    bw = nt.nodes.new("CompositorNodeRGBToBW"); nt.links.new(hs.outputs["Image"], bw.inputs[0])
    fac = nt.nodes.new("CompositorNodeMath"); fac.operation = "MULTIPLY_ADD"
    nt.links.new(bw.outputs[0], fac.inputs[0]); fac.inputs[1].default_value = POP_K; fac.inputs[2].default_value = 1.0
    up = nt.nodes.new("CompositorNodeMixRGB"); up.blend_type = "MULTIPLY"; up.inputs[0].default_value = 1.0
    nt.links.new(hs.outputs["Image"], up.inputs[1]); nt.links.new(fac.outputs[0], up.inputs[2])
    sel = nt.nodes.new("CompositorNodeMixRGB"); nt.links.new(cm.outputs["Matte"], sel.inputs[0])
    nt.links.new(hs.outputs["Image"], sel.inputs[1]); nt.links.new(up.outputs[0], sel.inputs[2])
    nt.links.new(sel.outputs[0], co.inputs["Image"])
    print("POP character lift on", cm.matte_id, flush=True)

# ------------------------------------------------------------------ render
if A["topcam"] == "1":
    for c in list(cam.constraints): cam.constraints.remove(c)
    cam.animation_data_clear(); cam.location = (3.0, 2.0, 14.0); cam.rotation_euler = (0, 0, 0); cam_d.animation_data_clear(); cam_d.lens = 20
    cam_d.dof.use_dof = False
os.makedirs(A["out"], exist_ok=True)
if A["save"]:
    bpy.ops.wm.save_as_mainfile(filepath=A["save"])
sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 94
if A["mode"] == "stills":
    for t in [float(x) for x in A["times"].split(",")]:
        sc.frame_set(int(round(F(t))))
        sc.render.filepath = os.path.join(A["out"], f"still_{FPS}fps_{t:05.2f}s.jpg")
        t0 = time.time(); bpy.ops.render.render(write_still=True)
        print(f"STILL t={t:.2f}s frame={sc.frame_current} took {time.time() - t0:.1f}s", flush=True)
else:
    sc.render.filepath = os.path.join(A["out"], "f_")
    t0 = time.time(); bpy.ops.render.render(animation=True)
    print(f"ANIM {sc.frame_end} frames took {time.time() - t0:.1f}s", flush=True)
