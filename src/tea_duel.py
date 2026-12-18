"""The Tea Duel: full 85.7 s Short, built headless in Blender 4.5 (EEVEE Next) on our engine and look.

Look, lit cards, character pop, compositor and the camera engine (bezier keys in seconds, eased, always moving,
animated focal length, DOF at f/1.8, motion blur 0.5) are the approved ones from build_scene.py. New here: four
sets (teahouse street + town gate, the lord's hall, the night tea room, the red bridge at sunrise), the Tea Duel cast
(assets/tea_v5, drawn by draw_tea_cast.py) and the 27 shots of storyboard_draft.md.

  blender -b --factory-startup -P src/tea_duel.py -- --mode stills --pct 50 --samples 24 --out review/tea_v1
  blender -b --factory-startup -P src/tea_duel.py -- --mode anim --pct 100 --samples 32 --out renders/tea_frames_30
  --shots 01,05   render only those shots' stills
"""
import bpy, bmesh, json, math, os, random, re, sys, time
import numpy as np
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
A = dict(fps=30, mode="stills", out="out", pct=50, samples=24, shots="", audit="1", pop="1", popk="3.4", save="", strip="0",
         tea="assets/tea_v5", base="", life="1", look="quad", clouds="0")
# v6 (2026-12-18, Mr. Quad's look): --look quad  Cycles + Poly Haven textures, props and HDRI skies (--look v5 = EEVEE look);
#   --clouds 1 keeps our puffy toon clouds in front of the HDRI sky.
# v5 (2026-12-18, rules from Mr. Quad's kit): --tea  cast folder (tea_v5 has blink + talk faces);
#   --life 1  blinks, lip sync, anticipation/overshoot/overlap, squash on takes, moving holds;
#   --base DIR (anim mode, with --shots)  render only those shots, copy every other frame from DIR, never overwrite.
for i in range(0, len(argv), 2):
    A[argv[i].lstrip("-")] = argv[i + 1]
A["out"] = os.path.abspath(A["out"])
FPS = int(A["fps"]); PCT = int(A["pct"]); SAMPLES = int(A["samples"])
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skill import sunaim, audit, fx, quadlook
TEA = os.path.join(ROOT, A["tea"])
LIFE = A["life"] == "1"
QUAD = A["look"] == "quad"
DUR = 86.35          # v6: the last word ends at 85.74 s; hold ~0.6 s after it (research rule), no call to action
random.seed(11)

def F(t):
    return 1 + t * FPS

# ------------------------------------------------------------------ render setup (as build_scene.py)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps, sc.render.fps_base = FPS, 1.0
sc.frame_start, sc.frame_end = 1, int(round(DUR * FPS))
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, PCT
sc.render.engine = "BLENDER_EEVEE_NEXT"
ee = sc.eevee
ee.taa_render_samples = SAMPLES
ee.use_raytracing = True; ee.ray_tracing_method = "SCREEN"
ee.ray_tracing_options.resolution_scale = "1"; ee.ray_tracing_options.trace_max_roughness = 0.6
ee.use_fast_gi = True; ee.use_shadows = True; ee.shadow_ray_count = 2; ee.shadow_step_count = 8
try:
    ee.shadow_pool_size = "1024"               # "Shadow buffer full" at the default 512 MB
except Exception as e:
    print("shadow pool", e)
ee.use_volumetric_shadows = True; ee.volumetric_tile_size = "8"; ee.volumetric_samples = 48
ee.volumetric_start, ee.volumetric_end = 0.5, 260
ee.use_gtao = True
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
sc.view_settings.view_transform = "AgX"
for look in ("AgX - Punchy", "Punchy", "AgX - Medium High Contrast"):
    try:
        sc.view_settings.look = look; break
    except TypeError:
        pass
sc.view_settings.exposure = 0.38          # v4: Gus frames are ~1/2 stop brighter (L 41-50 vs our 28-35)
if QUAD:   # v6: Mr. Quad's render (Cycles GPU, OIDN, fixed seed, AgX Medium High Contrast, no motion blur)
    quadlook.cycles(sc, SAMPLES); sc.render.use_motion_blur = False
    sc.view_settings.exposure = float(A.get("expo", 0.95))   # user 2026-12-18: brighter vibe

# ------------------------------------------------------------------ helpers
def link(ob, coll=None):
    (coll or sc.collection).objects.link(ob); return ob

def hexc(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x ** 2.2 for x in c)

def new_mat(name, color=(0.8, 0.8, 0.8), rough=0.5, emit=None, emit_str=0.0, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = emit_str
    return m

def nodes(m):
    return m.node_tree.nodes, m.node_tree.links

def obj_from_bm(name, bm, mats):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    return link(bpy.data.objects.new(name, me))

def bm_box(bm, c, s, mi=0, rz=0.0, ry=0.0, rx=0.0):
    M = Matrix.Translation(c) @ Euler((rx, ry, rz)).to_matrix().to_4x4() @ Matrix.Diagonal((*s, 1))
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    for f in {f for v in r["verts"] for f in v.link_faces}:
        f.material_index = mi

def bevel(ob, w=0.03, seg=2):
    md = ob.modifiers.new("bev", "BEVEL"); md.width = w; md.segments = seg; md.limit_method = "ANGLE"
    return ob

def empty(name, parent=None, loc=(0, 0, 0)):
    e = link(bpy.data.objects.new(name, None)); e.parent = parent; e.location = loc; return e

def set_interp(ob, mode, prefix=None, data=False):
    ad = (ob.data if data else ob).animation_data
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        if prefix is None or fc.data_path.startswith(prefix):
            for k in fc.keyframe_points:
                k.interpolation = mode

# ------------------------------------------------------------------ world: sky gradient + sun glow (as build_scene.py)
SUN_DIR = Vector((-1.0, -0.62, 0.30)).normalized()
w = bpy.data.worlds.new("Sky"); sc.world = w; w.use_nodes = True
wn, wl = w.node_tree.nodes, w.node_tree.links; wn.clear()
tc = wn.new("ShaderNodeTexCoord"); sep = wn.new("ShaderNodeSeparateXYZ"); wl.new(tc.outputs["Generated"], sep.inputs[0])
mr = wn.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = -0.04, 0.75
wl.new(sep.outputs["Z"], mr.inputs[0])
ramp = wn.new("ShaderNodeValToRGB"); cr = ramp.color_ramp
cr.elements[0].position, cr.elements[0].color = 0.0, (*hexc("#FF9558"), 1)
cr.elements[1].position, cr.elements[1].color = 1.0, (*hexc("#2F62C4"), 1)
for p, h in ((0.07, "#FFB878"), (0.16, "#F4B6A6"), (0.30, "#8FB8EE"), (0.55, "#4F86DA")):
    e = cr.elements.new(p); e.color = (*hexc(h), 1)
wl.new(mr.outputs[0], ramp.inputs[0])
dot = wn.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"; dot.inputs[1].default_value = SUN_DIR
wl.new(tc.outputs["Generated"], dot.inputs[0])
pw = wn.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 18.0
mx = wn.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; mx.inputs[1].default_value = 0.0
wl.new(dot.outputs["Value"], mx.inputs[0]); wl.new(mx.outputs[0], pw.inputs[0])
glow = wn.new("ShaderNodeMix"); glow.data_type = "RGBA"; glow.blend_type = "ADD"; glow.inputs["B"].default_value = (*hexc("#FFB067"), 1)
gm = wn.new("ShaderNodeMath"); gm.operation = "MULTIPLY"; gm.inputs[1].default_value = 0.95
wl.new(pw.outputs[0], gm.inputs[0]); wl.new(gm.outputs[0], glow.inputs["Factor"]); wl.new(ramp.outputs["Color"], glow.inputs["A"])
pw2 = wn.new("ShaderNodeMath"); pw2.operation = "POWER"; pw2.inputs[1].default_value = 2500.0; wl.new(mx.outputs[0], pw2.inputs[0])
dm = wn.new("ShaderNodeMath"); dm.operation = "MULTIPLY"; dm.inputs[1].default_value = 40.0; wl.new(pw2.outputs[0], dm.inputs[0])
disc = wn.new("ShaderNodeMix"); disc.data_type = "RGBA"; disc.blend_type = "ADD"; disc.inputs["B"].default_value = (*hexc("#FFE6B8"), 1)
wl.new(dm.outputs[0], disc.inputs["Factor"])
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.7
wl.new(glow.outputs["Result"], disc.inputs["A"]); wl.new(disc.outputs["Result"], bg.inputs["Color"])
# v4: the sky only LOOKS blue; the light it throws on the set is warm peach (Gus: everything bathed in warm light)
amb = wn.new("ShaderNodeBackground"); amb.inputs["Strength"].default_value = 0.85; amb.inputs["Color"].default_value = (*hexc("#FFC9A0"), 1)
lp = wn.new("ShaderNodeLightPath"); wsel = wn.new("ShaderNodeMixShader")
wl.new(lp.outputs["Is Camera Ray"], wsel.inputs[0]); wl.new(amb.outputs[0], wsel.inputs[1]); wl.new(bg.outputs[0], wsel.inputs[2])
wo = wn.new("ShaderNodeOutputWorld"); wl.new(wsel.outputs[0], wo.inputs["Surface"])
QW = QSEL = None
if QUAD:   # v6: real cloudy skies (Poly Haven puresky HDRIs), camera sees them saturated + graded, lighting sees them clamped
    QW, QSEL = quadlook.hdri_world(sc, {
        "street":  dict(hdri="kloofendal_48d_partly_cloudy_puresky", rot=float(A.get("skyrot", 150)), sat=1.3, cam=1.0, light=0.85,
                        grad=("#FFB27A", "#FFD6B4", "#FFFFFF"), light_tint="#FFC9A0"),
        "bridge":  dict(hdri="kloofendal_48d_partly_cloudy_puresky", rot=float(A.get("skyrot_b", 200)), sat=1.35, cam=1.05, light=0.85,
                        grad=("#FFA868", "#FFD2A8", "#8EA4DC"), light_tint="#FFC9A0"),     # Mr. Quad's river-dawn recipe
        "hall":    dict(hdri="kloofendal_48d_partly_cloudy_puresky", rot=150, sat=1.3, cam=1.0, light=0.6, light_tint="#FFC9A0"),
        "tearoom": dict(hdri="kloppenheim_07_puresky", rot=40, sat=1.4, cam=1.2, light=0.5, tint="#7088FF", light_tint="#B8C6FF"),
    })

def haze_box(name, loc, scale, density=0.0028, color="#FFE2C4", aniso=0.55):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.name = name; o.scale = scale
    m = bpy.data.materials.new(name); m.use_nodes = True; n = m.node_tree.nodes; n.clear()
    v = n.new("ShaderNodeVolumePrincipled"); v.inputs["Density"].default_value = density
    v.inputs["Color"].default_value = (*hexc(color), 1); v.inputs["Anisotropy"].default_value = aniso
    out = n.new("ShaderNodeOutputMaterial"); m.node_tree.links.new(v.outputs[0], out.inputs["Volume"])
    o.data.materials.append(m); o.visible_shadow = False
    return o
haze_box("HazeBox", (-20, -40, 22), (300, 300, 48), density=float(A.get("haze", 0.0003)) if QUAD else 0.0009, aniso=0.35 if QUAD else 0.55)   # Cycles scatters ~3x more

sun_d = bpy.data.lights.new("Sun", "SUN")
sun_d.energy = 7.2; sun_d.specular_factor = 0.5; sun_d.color = hexc("#FFBC7C"); sun_d.angle = math.radians(0.9)
sun_d.use_shadow_jitter = True; sun_d.shadow_jitter_overblur = 0.1
if QUAD:
    sun_d.angle = math.radians(2.5)       # Mr. Quad KEY_ANGLE: soft-edged, but one clear direction
sun = link(bpy.data.objects.new("Sun", sun_d)); sun.rotation_euler = SUN_DIR.to_track_quat("Z", "Y").to_euler()
if QUAD:
    sun.visible_glossy = False            # its mirror image in the river blew out into a white blob (Cycles); water still reflects the sky
sunaim.cool_fill(link, SUN_DIR, energy=1.5, color=(0.66, 0.56, 1.0))   # v4: violet, not blue
_bd = bpy.data.lights.new("WarmBounce", "SUN"); _bd.energy = 0.9; _bd.color = hexc("#FF9E62"); _bd.use_shadow = False; _bd.specular_factor = 0.0
_bo = link(bpy.data.objects.new("WarmBounce", _bd))             # light thrown back up off the sunlit ground: warm eaves and undersides
_bo.rotation_euler = Vector((-SUN_DIR.x * 0.4, -SUN_DIR.y * 0.4, -1.0)).normalized().to_track_quat("Z", "Y").to_euler()

# ------------------------------------------------------------------ materials
def stone_floor(name="WetStone", c1="#B49A84", c2="#D0B8A0", mortar="#7A6252", scale=0.8):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")
    br = n.new("ShaderNodeTexBrick"); br.offset = 0.42; br.offset_frequency = 1; br.squash = 0.75; br.squash_frequency = 3
    br.inputs["Color1"].default_value = (*hexc(c1), 1); br.inputs["Color2"].default_value = (*hexc(c2), 1)
    br.inputs["Mortar"].default_value = (*hexc(mortar), 1)
    br.inputs["Scale"].default_value = scale; br.inputs["Mortar Size"].default_value = 0.014; br.inputs["Mortar Smooth"].default_value = 0.3
    br.inputs["Brick Width"].default_value = 1.35; br.inputs["Row Height"].default_value = 0.85
    l.new(tc.outputs["Object"], br.inputs["Vector"])
    noi = n.new("ShaderNodeTexNoise"); noi.inputs["Scale"].default_value = 7.0; noi.inputs["Detail"].default_value = 6
    l.new(tc.outputs["Object"], noi.inputs["Vector"])
    grain = n.new("ShaderNodeMix"); grain.data_type = "RGBA"; grain.blend_type = "OVERLAY"; grain.inputs["Factor"].default_value = 0.35
    l.new(br.outputs["Color"], grain.inputs["A"]); l.new(noi.outputs["Color"], grain.inputs["B"])
    pn = n.new("ShaderNodeTexNoise"); pn.inputs["Scale"].default_value = 0.14; pn.inputs["Detail"].default_value = 3
    l.new(tc.outputs["Object"], pn.inputs["Vector"])
    pr = n.new("ShaderNodeMapRange"); pr.inputs[1].default_value, pr.inputs[2].default_value = 0.50, 0.545
    l.new(pn.outputs["Fac"], pr.inputs[0])
    dark = n.new("ShaderNodeMix"); dark.data_type = "RGBA"; dark.blend_type = "MULTIPLY"; dark.inputs["B"].default_value = (0.62, 0.56, 0.58, 1)
    l.new(grain.outputs["Result"], dark.inputs["A"]); l.new(pr.outputs[0], dark.inputs["Factor"])
    l.new(dark.outputs["Result"], b.inputs["Base Color"])
    rough = n.new("ShaderNodeMapRange"); rough.inputs[3].default_value, rough.inputs[4].default_value = 0.42, 0.025
    l.new(pr.outputs[0], rough.inputs[0])
    gr = n.new("ShaderNodeMath"); gr.operation = "MULTIPLY"; gr.inputs[1].default_value = 0.45; l.new(br.outputs["Fac"], gr.inputs[0])
    rg = n.new("ShaderNodeMath"); rg.operation = "MAXIMUM"; l.new(rough.outputs[0], rg.inputs[0]); l.new(gr.outputs[0], rg.inputs[1])
    l.new(rg.outputs[0], b.inputs["Roughness"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3
    l.new(br.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return m

def plaster(name, h, var=0.12):
    m = new_mat(name, hexc(h), 0.75); n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); noi = n.new("ShaderNodeTexNoise"); noi.inputs["Scale"].default_value = 2.5; noi.inputs["Detail"].default_value = 8
    l.new(tc.outputs["Object"], noi.inputs["Vector"])
    mx_ = n.new("ShaderNodeMix"); mx_.data_type = "RGBA"; mx_.blend_type = "MULTIPLY"; mx_.inputs["Factor"].default_value = var
    mx_.inputs["A"].default_value = (*hexc(h), 1); l.new(noi.outputs["Color"], mx_.inputs["B"]); l.new(mx_.outputs["Result"], b.inputs["Base Color"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08; l.new(noi.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return add_texture(m, grime=0.85, gh=1.7, mottle=0.55, mscale=2.2, speckle=0.28)

def tiles(name, h1, h2, scale=3.2, bw=0.45, rh=0.22):
    m = new_mat(name, hexc(h1), 0.45); n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); br = n.new("ShaderNodeTexBrick")
    br.inputs["Color1"].default_value = (*hexc(h1), 1); br.inputs["Color2"].default_value = (*hexc(h2), 1)
    br.inputs["Mortar"].default_value = (*[c * 0.45 for c in hexc(h1)], 1)
    br.inputs["Scale"].default_value = scale; br.inputs["Mortar Size"].default_value = 0.025; br.offset = 0.5
    br.inputs["Brick Width"].default_value = bw; br.inputs["Row Height"].default_value = rh
    l.new(tc.outputs["Object"], br.inputs["Vector"]); l.new(br.outputs["Color"], b.inputs["Base Color"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.5; l.new(br.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return m

def planks(name, h1, h2, rough=0.5, scale=1.6):
    m = tiles(name, h1, h2, scale, 2.4, 0.11); m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = rough
    return add_texture(m, grain=0.75, axis="Y", gscale=11.0, knots=0.85, kscale=2.2, mottle=0.35, speckle=0.25)

# ---- v4 surface texture (Gus sets are 2-4x more textured: wood grain + knots, grimy plaster, worn lacquer)
def _base_out(m):
    n, l = nodes(m); s_ = n["Principled BSDF"].inputs["Base Color"]
    if s_.is_linked:
        return s_.links[0].from_socket
    rgb = n.new("ShaderNodeRGB"); rgb.outputs[0].default_value = s_.default_value; return rgb.outputs[0]

def add_texture(m, grain=0.0, axis="X", gscale=7.0, knots=0.0, kscale=1.6, grime=0.0, gh=1.4, mottle=0.0, mscale=1.8,
                dark=(0.42, 0.30, 0.30), bump=0.0, seams=0.0, seam_axis=None, speckle=0.18):
    """Multiplies the material's base colour by wood grain (thin dark streaks), knots (dark dots), grime (darker toward
    the object's bottom, violet-brown) and mottle (big soft blotches). Object coordinates, so no UVs needed."""
    n, l = nodes(m); b = n["Principled BSDF"]; col = _base_out(m)
    tc = n.new("ShaderNodeTexCoord"); hts = []
    def darken(col, fac_sock, amt, c):
        mm = n.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = amt; mm.use_clamp = True
        l.new(fac_sock, mm.inputs[0])
        mx_ = n.new("ShaderNodeMix"); mx_.data_type = "RGBA"; mx_.blend_type = "MULTIPLY"; mx_.inputs["B"].default_value = (*c, 1)
        l.new(mm.outputs[0], mx_.inputs["Factor"]); l.new(col, mx_.inputs["A"]); return mx_.outputs["Result"]
    if grain:
        wv = n.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = axis; wv.inputs["Scale"].default_value = gscale
        wv.inputs["Distortion"].default_value = 9.0; wv.inputs["Detail"].default_value = 3.0; wv.inputs["Detail Scale"].default_value = 1.2
        l.new(tc.outputs["Object"], wv.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = 0.35, 0.80; l.new(wv.outputs["Fac"], mr.inputs[0])
        col = darken(col, mr.outputs[0], grain, dark); hts.append(mr.outputs[0])
    if seams:                                           # plank seams: a thin dark line every `seams` metres
        sw = n.new("ShaderNodeTexWave"); sw.wave_type = "BANDS"; sw.bands_direction = seam_axis or axis; sw.wave_profile = "SAW"
        sw.inputs["Scale"].default_value = 1.0 / seams / 1.0; sw.inputs["Distortion"].default_value = 0.0
        mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.159, 0.159, 0.159)   # wave period 1 -> 1 m
        l.new(tc.outputs["Object"], mp.inputs["Vector"]); l.new(mp.outputs["Vector"], sw.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = 0.90, 0.98; l.new(sw.outputs["Fac"], mr.inputs[0])
        col = darken(col, mr.outputs[0], 0.75, (0.30, 0.20, 0.22))
    if speckle:                                         # fine painterly grain on everything (Gus surfaces are never flat)
        sk = n.new("ShaderNodeTexNoise"); sk.inputs["Scale"].default_value = 38.0; sk.inputs["Detail"].default_value = 4.0
        l.new(tc.outputs["Object"], sk.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = 0.42, 0.62; l.new(sk.outputs["Fac"], mr.inputs[0])
        col = darken(col, mr.outputs[0], speckle, (0.72, 0.64, 0.68))
    if knots:
        vo = n.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = kscale; l.new(tc.outputs["Object"], vo.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = 0.075, 0.035; l.new(vo.outputs["Distance"], mr.inputs[0])
        col = darken(col, mr.outputs[0], knots, (0.22, 0.14, 0.14))
    if mottle:
        no = n.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = mscale; no.inputs["Detail"].default_value = 5.0
        l.new(tc.outputs["Object"], no.inputs["Vector"])
        mr = n.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = 0.45, 0.68; l.new(no.outputs["Fac"], mr.inputs[0])
        col = darken(col, mr.outputs[0], mottle, (0.70, 0.60, 0.62)); hts.append(mr.outputs[0])
    if grime:
        sp = n.new("ShaderNodeSeparateXYZ"); l.new(tc.outputs["Object"], sp.inputs[0])
        no = n.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 4.0; no.inputs["Detail"].default_value = 6.0
        l.new(tc.outputs["Object"], no.inputs["Vector"])
        ad = n.new("ShaderNodeMath"); ad.operation = "MULTIPLY_ADD"; l.new(no.outputs["Fac"], ad.inputs[0]); ad.inputs[1].default_value = 0.5
        l.new(sp.outputs["Z"], ad.inputs[2])
        mr = n.new("ShaderNodeMapRange"); mr.inputs[1].default_value, mr.inputs[2].default_value = gh, 0.25; l.new(ad.outputs[0], mr.inputs[0])
        col = darken(col, mr.outputs[0], grime, (0.55, 0.42, 0.50))
    l.new(col, b.inputs["Base Color"])
    if bump and hts and not b.inputs["Normal"].is_linked:
        bp = n.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; l.new(hts[0], bp.inputs["Height"]); l.new(bp.outputs[0], b.inputs["Normal"])
    return m

def tatami():
    m = new_mat("Tatami", hexc("#C2B57A"), 0.8); n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); br = n.new("ShaderNodeTexBrick"); br.offset = 0.5
    br.inputs["Color1"].default_value = (*hexc("#C9BC7E"), 1); br.inputs["Color2"].default_value = (*hexc("#B8AB6E"), 1)
    br.inputs["Mortar"].default_value = (*hexc("#2E2A22"), 1); br.inputs["Scale"].default_value = 0.55
    br.inputs["Mortar Size"].default_value = 0.035; br.inputs["Brick Width"].default_value = 1.8; br.inputs["Row Height"].default_value = 0.9
    l.new(tc.outputs["Object"], br.inputs["Vector"])
    wave = n.new("ShaderNodeTexWave"); wave.inputs["Scale"].default_value = 60; wave.wave_type = "BANDS"; wave.bands_direction = "X"
    l.new(tc.outputs["Object"], wave.inputs["Vector"])
    mx_ = n.new("ShaderNodeMix"); mx_.data_type = "RGBA"; mx_.blend_type = "OVERLAY"; mx_.inputs["Factor"].default_value = 0.12
    l.new(br.outputs["Color"], mx_.inputs["A"]); l.new(wave.outputs["Color"], mx_.inputs["B"]); l.new(mx_.outputs["Result"], b.inputs["Base Color"])
    return m

def paper(name, glow="#9DB4FF", strength=0.0):
    m = new_mat(name, hexc("#F4EEDC"), 0.9, hexc(glow), strength)
    m.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.2
    return m

def water():
    m = new_mat("River", hexc("#2D4A5E"), 0.04); n, l = nodes(m); b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord"); noi = n.new("ShaderNodeTexNoise"); noi.inputs["Scale"].default_value = 1.2; noi.inputs["Detail"].default_value = 4
    l.new(tc.outputs["Object"], noi.inputs["Vector"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
    l.new(noi.outputs["Fac"], bump.inputs["Height"]); l.new(bump.outputs[0], b.inputs["Normal"])
    return m

M_FLOOR = add_texture(stone_floor(scale=1.35, mortar="#5E4A44"), mottle=0.4, mscale=1.4, speckle=0.3)
M_DWOOD = add_texture(new_mat("DarkWood", hexc("#5A3826"), 0.55), grain=0.8, axis="X", gscale=10.0, knots=0.85, mottle=0.35, dark=(0.45, 0.32, 0.30), seams=0.17, speckle=0.25)
M_WOOD = add_texture(new_mat("Wood", hexc("#8A6038"), 0.6), grain=0.8, axis="X", gscale=10.0, knots=0.85, mottle=0.35, seams=0.15, speckle=0.25)
M_PLASTER = [plaster("Plaster_cream", "#F1DDBB"), plaster("Plaster_sand", "#E6CB8E"), plaster("Plaster_white", "#F4EEE2")]
M_TILE = add_texture(tiles("RoofTile", "#56607A", "#46506A"), mottle=0.5, mscale=1.6, speckle=0.3)
M_TILE_R = tiles("RoofTileRed", "#B23A2F", "#962F28")
M_LITWIN = new_mat("ShopGlow", hexc("#FFB45A"), 0.3, hexc("#FFB45A"), 2.0)
M_DARK = new_mat("Doorway", hexc("#1A1416"), 0.8)
M_NOREN = [new_mat("Noren_indigo", hexc("#2E3E6E"), 0.8), new_mat("Noren_red", hexc("#A8322B"), 0.8), new_mat("Noren_brown", hexc("#6A4A2C"), 0.8)]
M_LANT = new_mat("RedLantern", hexc("#E0452F"), 0.4, hexc("#FF5A30"), 6.0)
M_LANT_W = new_mat("PaperLantern", hexc("#FFE2A8"), 0.4, hexc("#FFC066"), 5.0)
M_RED = add_texture(new_mat("RedLacquer", hexc("#C23A2C"), 0.3), grain=0.35, axis="Y", gscale=8.0, mottle=0.35, grime=0.4, gh=0.9, dark=(0.55, 0.30, 0.35), speckle=0.2)
M_GOLD = new_mat("Gold", hexc("#E2B23C"), 0.28, metal=0.9)
M_IRON = new_mat("Iron", hexc("#25262C"), 0.45, metal=0.6)
M_BLACK = new_mat("BlackLacquer", hexc("#121016"), 0.2)
M_BARK = add_texture(new_mat("Bark", hexc("#5A3826"), 0.85), grain=0.6, axis="X", gscale=14.0, mottle=0.3)
M_MTN = new_mat("Mountain", hexc("#8C86B6"), 0.9)
M_CLOUD = new_mat("Cloud", hexc("#FFF0E0"), 1.0, hexc("#FFD9B8"), 0.9)
LEAF_MATS = []
for h in ("#D9472B", "#E8742A", "#C2302A", "#F2A73A", "#F2C230", "#E05A1E"):
    m = new_mat("Leaves" + h, hexc(h), 0.7); n, l = nodes(m); b = n["Principled BSDF"]
    b.inputs["Subsurface Weight"].default_value = 0.25; b.inputs["Subsurface Radius"].default_value = (0.4, 0.2, 0.1)
    tcn = n.new("ShaderNodeTexCoord"); nn = n.new("ShaderNodeTexNoise"); nn.inputs["Scale"].default_value = 1.6
    l.new(tcn.outputs["Object"], nn.inputs["Vector"])
    mx_ = n.new("ShaderNodeMix"); mx_.data_type = "RGBA"; mx_.blend_type = "OVERLAY"; mx_.inputs["Factor"].default_value = 0.5
    mx_.inputs["A"].default_value = (*hexc(h), 1); l.new(nn.outputs["Color"], mx_.inputs["B"]); l.new(mx_.outputs["Result"], b.inputs["Base Color"])
    LEAF_MATS.append(m)
M_LEAF = [new_mat("Leaf" + h, hexc(h), 0.5) for h in ("#E8742A", "#D9472B", "#F2A73A", "#C2302A")]
TREE_TEX = bpy.data.textures.new("blob", "CLOUDS"); TREE_TEX.noise_scale = 0.32
M_PINE = new_mat("PineNeedles", hexc("#3F7A3E"), 0.75)
M_BAMBOO = new_mat("Bamboo", hexc("#7FB040"), 0.45)
M_BAMBOO_D = new_mat("BambooNode", hexc("#4E7A26"), 0.5)
M_STONE = add_texture(new_mat("LanternStone", hexc("#A8A2A6"), 0.85), mottle=0.55, mscale=3.0, grime=0.4, gh=0.8, bump=0.3)
M_BANNER = [new_mat("Banner" + h, hexc(h), 0.8) for h in ("#C8302A", "#2E4E9A", "#E8B02E", "#F4EEE2")]
M_PAPER_L = new_mat("StringLantern", hexc("#FFF1CF"), 0.5, hexc("#FFD58A"), 2.2)

# ------------------------------------------------------------------ places: each set is built in its own local frame
PLACES = {"street": (Vector((0, 0, 0)), 0.0),
          "bridge": (Vector((0, -130, 0)), math.radians(122)),     # local +Y looks toward the low sun
          "tearoom": (Vector((600, 0, 0)), 0.0),
          "hall": (Vector((600, 80, 0)), 0.0)}

def W(place, p):
    o, yaw = PLACES[place]; p = Vector(p)
    return o + Matrix.Rotation(yaw, 3, "Z") @ p

class SetBuild:
    def __init__(self, place):
        self.place = place
    def __enter__(self):
        self.before = set(bpy.data.objects); return self
    def __exit__(self, *a):
        o, yaw = PLACES[self.place]
        root = empty("SET_" + self.place); root.location = o; root.rotation_euler = (0, 0, yaw)
        for ob in set(bpy.data.objects) - self.before:
            if ob is not root and ob.parent is None:
                ob.parent = root

def tree(x, y, s=1.0, mi=None, z=0.0):
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.26 * s, radius2=0.12 * s, depth=3.0 * s, location=(x, y, z + 1.5 * s))
    bpy.context.object.data.materials.append(M_BARK)
    mat = LEAF_MATS[mi if mi is not None else random.randrange(len(LEAF_MATS))]
    for k in range(random.randint(11, 15)):
        a = random.uniform(0, 2 * math.pi); r = random.uniform(0.3, 1.35) * s
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=random.uniform(0.6, 1.1) * s,
                                              location=(x + math.cos(a) * r, y + math.sin(a) * r, z + (3.2 + random.uniform(-0.3, 1.1)) * s))
        bl = bpy.context.object; bl.data.materials.append(mat); bl.scale.z = 0.8
        md = bl.modifiers.new("d", "DISPLACE"); md.texture = TREE_TEX; md.strength = 0.42 * s; md.texture_coords = "GLOBAL"
        bpy.ops.object.shade_smooth()

def mountains(cx, cy, spread=1.0):
    for (mx_, my_, r_, h_) in ((-60, 260, 90, 55), (40, 300, 120, 75), (130, 250, 80, 48), (-160, 320, 110, 70), (200, 340, 140, 85)):
        bpy.ops.mesh.primitive_cone_add(vertices=9, radius1=r_, radius2=r_ * 0.08, depth=h_ * 2, location=(cx + mx_ * spread, cy + my_, -10 + h_ * 0.6))
        o = bpy.context.object; o.data.materials.append(M_MTN); o.rotation_euler.z = random.uniform(0, 1)

def cloud(c, s):
    for k in range(9):
        off = Vector((random.uniform(-1.6, 1.6), random.uniform(-0.6, 0.6), random.uniform(0, 0.7))) * s
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=random.uniform(0.6, 1.0) * s, location=Vector(c) + off)
        o = bpy.context.object; o.scale.z = 0.62; o.data.materials.append(M_CLOUD); bpy.ops.object.shade_smooth(); o.visible_shadow = False
        if QUAD and A["clouds"] != "1":
            o.hide_render = True; o.hide_viewport = True       # v6: the HDRI sky has real clouds

def gable_roof(bm, w, d, z, rise, ov, mi, sweep=0.25):
    """A tiled gable along X with a little upturn at the eaves (Japanese look)."""
    hw, hd = w / 2 + ov, d / 2 + ov
    vs = [bm.verts.new(v) for v in ((-hw, -hd, z - sweep * 0.3), (hw, -hd, z - sweep * 0.3), (hw, hd, z - sweep * 0.3), (-hw, hd, z - sweep * 0.3),
                                    (-hw, -hd * 0.6, z + rise * 0.32), (hw, -hd * 0.6, z + rise * 0.32), (hw, hd * 0.6, z + rise * 0.32), (-hw, hd * 0.6, z + rise * 0.32),
                                    (-hw, 0, z + rise), (hw, 0, z + rise))]
    for idx in ((0, 1, 5, 4), (4, 5, 9, 8), (3, 7, 6, 2), (7, 8, 9, 6), (0, 4, 8, 7, 3), (1, 2, 6, 9, 5), (0, 3, 2, 1)):
        bm.faces.new([vs[i] for i in idx]).material_index = mi
    bm_box(bm, (0, 0, z + rise + 0.06), (w + 2 * ov + 0.1, 0.22, 0.16), mi)     # ridge

def lantern(x, y, z, mat=None, light=True, color="#FF7A40", energy=25, r=0.2):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=r, location=(x, y, z))
    o = bpy.context.object; o.scale.z = 1.3; o.data.materials.append(mat or M_LANT); bpy.ops.object.shade_smooth()
    for dz in (r * 1.25, -r * 1.25):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=r * 0.55, depth=0.05, location=(x, y, z + dz))
        bpy.context.object.data.materials.append(M_BLACK)
    if light:
        ld = bpy.data.lights.new("LanternLight", "POINT"); ld.energy = energy; ld.color = hexc(color); ld.shadow_soft_size = 0.15
        ld.use_shadow = False                  # glow only: dozens of shadowed lanterns overflow the shadow pool (8 s/frame)
        ld.use_custom_distance = True; ld.cutoff_distance = 9
        lo = link(bpy.data.objects.new("LanternLight", ld)); lo.location = (x, y, z)

def machiya(name, w, d, noren, plaster_m, lit=True):
    """A two-storey shop front, front face at y=-d/2 facing -Y."""
    bm = bmesh.new(); fy = -d / 2
    bm_box(bm, (0, 0, 1.55), (w, d, 3.1), 0)                                       # ground floor, dark wood
    bm_box(bm, (0, 0.35, 4.2), (w, d - 0.7, 2.2), 1)                                # upper floor plaster
    bm_box(bm, (0, fy + 0.30, 3.1), (w + 0.04, 0.12, 0.18), 0)                      # beam
    # hisashi (small roof over the shop front)
    hv = [bm.verts.new(v) for v in ((-w / 2 - 0.1, fy - 0.95, 2.95), (w / 2 + 0.1, fy - 0.95, 2.95), (w / 2 + 0.1, fy + 0.35, 3.45), (-w / 2 - 0.1, fy + 0.35, 3.45))]
    bm.faces.new(hv).material_index = 2
    hv2 = [bm.verts.new(v) for v in ((-w / 2 - 0.1, fy - 0.95, 2.87), (w / 2 + 0.1, fy - 0.95, 2.87), (w / 2 + 0.1, fy + 0.35, 3.37), (-w / 2 - 0.1, fy + 0.35, 3.37))]
    bm.faces.new(hv2[::-1]).material_index = 0
    gable_roof(bm, w, d - 0.7, 5.3, 1.5, 0.55, 2)
    # lattice front with a warm glow behind, and a doorway with noren
    door_w = 1.3
    bm_box(bm, (0, fy - 0.01, 1.35), (w - 0.3, 0.02, 2.3), 3 if lit else 4)
    bm_box(bm, (0, fy - 0.02, 1.15), (door_w, 0.02, 2.3), 4)
    x = -w / 2 + 0.2
    while x < w / 2 - 0.15:
        if abs(x) > door_w / 2 + 0.03:
            bm_box(bm, (x, fy - 0.05, 1.35), (0.045, 0.06, 2.3), 0)
        x += 0.13
    for zz in (0.18, 2.52):
        bm_box(bm, (0, fy - 0.06, zz), (w - 0.2, 0.08, 0.1), 0)
    for k in range(3):                                                              # noren panels
        xc = -door_w / 2 + door_w / 6 + k * door_w / 3
        bm_box(bm, (xc, fy - 0.12, 2.05), (door_w / 3 - 0.04, 0.02, 0.85), 5)
    bm_box(bm, (0, fy - 0.12, 2.5), (door_w + 0.2, 0.05, 0.05), 0)
    # upper window: dark slots behind wooden bars
    bm_box(bm, (0, fy + 0.34, 4.1), (w * 0.55, 0.02, 0.9), 4)
    xb = -w * 0.25
    while xb <= w * 0.25:
        bm_box(bm, (xb, fy + 0.32, 4.1), (0.06, 0.05, 0.9), 0); xb += 0.16
    ob = obj_from_bm(name, bm, [M_DWOOD, plaster_m, M_TILE, M_LITWIN, M_DARK, noren])
    return bevel(ob, 0.02)

def pagoda(x, y, s=1.0):
    bm = bmesh.new(); z = 0.0; size = 7.0 * s
    for k in range(5):
        h = (3.4 - k * 0.25) * s
        bm_box(bm, (0, 0, z + h / 2), (size, size, h), 0)
        r = size / 2 + 1.6 * s; zt = z + h
        v = [bm.verts.new(p) for p in ((-r, -r, zt - 0.3 * s), (r, -r, zt - 0.3 * s), (r, r, zt - 0.3 * s), (-r, r, zt - 0.3 * s),
                                        (-size / 2 * 0.8, -size / 2 * 0.8, zt + 0.6 * s), (size / 2 * 0.8, -size / 2 * 0.8, zt + 0.6 * s),
                                        (size / 2 * 0.8, size / 2 * 0.8, zt + 0.6 * s), (-size / 2 * 0.8, size / 2 * 0.8, zt + 0.6 * s))]
        for idx in ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0)):
            bm.faces.new([v[i] for i in idx]).material_index = 1
        z = zt + 0.6 * s; size *= 0.84
    bm_box(bm, (0, 0, z + 2.5 * s), (0.35 * s, 0.35 * s, 5 * s), 2)
    for k in range(6):
        bm_box(bm, (0, 0, z + 1.0 * s + k * 0.6 * s), (0.9 * s - k * 0.08 * s, 0.9 * s - k * 0.08 * s, 0.1 * s), 2)
    o = obj_from_bm("Pagoda", bm, [M_RED, M_TILE, M_GOLD]); o.location = (x, y, 0)
    return o

# ------------------------------------------------------------------ set dressing (Gus-style density)
M_BAMBOO_LEAF = new_mat("BambooLeaves", hexc("#6FA83A"), 0.7)
def _cyl(bm, x, y, z, r, h, mi, seg=10):
    g = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h, matrix=Matrix.Translation((x, y, z + h / 2)))
    for f in {f for v in g["verts"] for f in v.link_faces}:
        f.material_index = mi

def bamboo_clump(x, y, n=7, h=6.0, z=0.0, spread=0.6, name="Bamboo"):
    bm = bmesh.new()
    for i in range(n):
        bx, by = x + random.uniform(-spread, spread), y + random.uniform(-spread, spread)
        hh = h * random.uniform(0.7, 1.1); r = random.uniform(0.05, 0.085)
        _cyl(bm, bx, by, z, r, hh, 0)
        zz = z + random.uniform(0.3, 0.6)
        while zz < z + hh - 0.2:
            _cyl(bm, bx, by, zz, r * 1.18, 0.045, 1); zz += random.uniform(0.45, 0.6)
    ob = obj_from_bm(name, bm, [M_BAMBOO, M_BAMBOO_D])
    for i in range(max(2, n // 2)):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=random.uniform(0.5, 0.8),
                                              location=(x + random.uniform(-spread, spread), y + random.uniform(-spread, spread), z + h * random.uniform(0.75, 1.0)))
        bl = bpy.context.object; bl.data.materials.append(M_BAMBOO_LEAF); bl.scale = (1.2, 1.2, 0.7)
        md = bl.modifiers.new("d", "DISPLACE"); md.texture = TREE_TEX; md.strength = 0.35; md.texture_coords = "GLOBAL"
        bpy.ops.object.shade_smooth()
    return ob

def stone_lantern(x, y, z=0.0, s=1.0):
    bm = bmesh.new()
    for (cz, w, h) in ((0.08, 0.55, 0.16), (0.55, 0.18, 0.8), (1.0, 0.42, 0.10), (1.17, 0.32, 0.26), (1.37, 0.62, 0.12), (1.47, 0.36, 0.12), (1.58, 0.12, 0.14)):
        bm_box(bm, (0, 0, cz * s), (w * s, w * s, h * s), 0)
    bm_box(bm, (0, 0, 1.17 * s), (0.34 * s, 0.2 * s, 0.16 * s), 1); bm_box(bm, (0, 0, 1.17 * s), (0.2 * s, 0.34 * s, 0.16 * s), 1)
    o = bevel(obj_from_bm("StoneLantern", bm, [M_STONE, M_PAPER_L]), 0.02); o.location = (x, y, z)
    return o

def nobori(x, y, z=0.0, mi=0, h=3.2, face_x=True):
    bm = bmesh.new()
    _cyl(bm, 0, 0, 0, 0.035, h + 0.2, 0, 8)
    bm_box(bm, (0.30 if face_x else 0, 0 if face_x else 0.30, h - 0.05), (0.62 if face_x else 0.03, 0.03 if face_x else 0.62, 0.05), 0)
    bm_box(bm, (0.30 if face_x else 0, 0 if face_x else 0.30, h - 1.0), (0.56 if face_x else 0.02, 0.02 if face_x else 0.56, 1.9), 1)
    bm_box(bm, (0.30 if face_x else 0, 0 if face_x else 0.30, h - 0.28), (0.57 if face_x else 0.025, 0.025 if face_x else 0.57, 0.22), 2)
    bm_box(bm, (0.30 if face_x else 0, 0 if face_x else 0.30, h - 1.0), (0.18 if face_x else 0.026, 0.026 if face_x else 0.18, 0.18), 2)
    o = obj_from_bm("Nobori", bm, [M_DWOOD, M_BANNER[mi % 3], M_BANNER[3]]); o.location = (x, y, z)
    return o

def barrel(x, y, z=0.0, s=1.0):
    if QUAD:   # v6: a real asset first (Mr. Quad), hand-built only as the fallback
        o = quadlook.ph_model("wooden_barrels_01", 1.0 * s, (x, y, z), random.uniform(0, 360), tint="#E8C8A8")
        if o is not None:
            return o
    bm = bmesh.new(); _cyl(bm, 0, 0, 0, 0.30 * s, 0.75 * s, 0, 14)
    for zz in (0.12, 0.6):
        _cyl(bm, 0, 0, zz * s, 0.315 * s, 0.05 * s, 1, 14)
    o = obj_from_bm("Barrel", bm, [M_WOOD, M_IRON]); o.location = (x, y, z)
    return o

def crate_stack(x, y, z=0.0, rz=0.0):
    if QUAD:
        o = quadlook.ph_model("wooden_crate_01", 0.55, (x, y, z), math.degrees(rz) + 8)
        if o is not None:
            quadlook.ph_model("wooden_crate_01", 0.5, (x + 0.15, y + 0.02, z + 0.55), math.degrees(rz) - 14)
            quadlook.ph_model("wooden_bucket_01", 0.38, (x + 0.05, y + 0.62, z), 30)
            return o
    bm = bmesh.new()
    for (cx, cy, cz, w) in ((0, 0, 0.25, 0.5), (0.52, 0.05, 0.22, 0.44), (0.2, 0.02, 0.72, 0.44)):
        bm_box(bm, (cx, cy, cz), (w, w, w), 0); bm_box(bm, (cx, cy - w / 2 - 0.005, cz), (w * 0.95, 0.01, 0.06), 1)
    o = bevel(obj_from_bm("Crates", bm, [M_WOOD, M_DWOOD]), 0.015); o.location = (x, y, z); o.rotation_euler.z = rz
    return o

def lantern_string(x0, x1, y, z, n=9, sag=0.45, name="LanternString"):
    bm = bmesh.new(); pts = []
    for i in range(n + 1):
        t = i / n; pts.append((x0 + (x1 - x0) * t, y, z - sag * (1 - (2 * t - 1) ** 2)))
    for a, b_ in zip(pts, pts[1:]):
        L = math.hypot(b_[0] - a[0], b_[2] - a[2]); ang = math.atan2(b_[2] - a[2], b_[0] - a[0])
        bm_box(bm, ((a[0] + b_[0]) / 2, y, (a[2] + b_[2]) / 2), (L, 0.015, 0.015), 0, ry=-ang)
    for i in range(1, n):
        px_, _, pz_ = pts[i]
        g = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.17, matrix=Matrix.Translation((px_, y, pz_ - 0.26)) @ Matrix.Diagonal((1, 1, 1.3, 1)))
        for f in {f for v in g["verts"] for f in v.link_faces}:
            f.material_index = 1
        bm_box(bm, (px_, y, pz_ - 0.04), (0.18, 0.18, 0.04), 0)
    return obj_from_bm(name, bm, [M_BLACK, M_PAPER_L])

def boat(x, y, z, rz=0.0):
    bm = bmesh.new()
    bm_box(bm, (0, 0, 0.15), (1.1, 4.0, 0.3), 0); bm_box(bm, (0, 2.1, 0.25), (0.7, 0.5, 0.25), 0); bm_box(bm, (0, -2.1, 0.25), (0.7, 0.5, 0.25), 0)
    bm_box(bm, (0, -0.4, 0.75), (0.9, 1.4, 0.06), 1); bm_box(bm, (0, -0.4, 0.45), (0.06, 0.06, 0.6), 0)
    o = bevel(obj_from_bm("Boat", bm, [M_WOOD, M_BANNER[0]]), 0.02); o.location = (x, y, z); o.rotation_euler.z = rz
    lantern(x + 0.3, y + 1.6, z + 0.9, M_LANT_W, light=False, r=0.13)
    return o

def rocks(x, y, z, n=4, s=1.0):
    for i in range(n):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=random.uniform(0.25, 0.6) * s,
                                              location=(x + random.uniform(-1, 1) * s, y + random.uniform(-1.2, 1.2) * s, z))
        o = bpy.context.object; o.scale.z = 0.55; o.data.materials.append(M_STONE)

M_DEBUG = None

# ================================================================== SET 1: teahouse street + town gate
with SetBuild("street"):
    bpy.ops.mesh.primitive_plane_add(size=1); fl = bpy.context.object; fl.name = "StreetFloor"
    fl.scale = (14, 70, 1); fl.location = (0, 18, 0); fl.data.materials.append(M_FLOOR)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.lightprobe_add(type="PLANE", location=(0, 10, 0.002)); bpy.context.object.scale = (5, 22, 1)
    for side, rz in ((-1, math.pi / 2), (1, -math.pi / 2)):
        y = -12.0
        k = 0
        while y < 23:
            wd = random.uniform(4.2, 5.6)
            if side == -1 and 7.8 < y + wd / 2 < 11.5:          # a gap with a maple + the tea stall on the left
                y += 3.2; continue
            o = machiya(f"Shop{side}_{k}", wd, 6.0, M_NOREN[(k + (side > 0)) % 3], M_PLASTER[k % 3], lit=random.random() < 0.8)
            o.location = (side * 7.6, y + wd / 2, 0); o.rotation_euler.z = rz
            if random.random() < 0.85:                           # red lantern by the door
                lantern(side * 4.35, y + wd / 2 + side * 0.0 + 0.95, 2.45, energy=18)
            y += wd + 0.06; k += 1
    tree(-6.0, 9.6, 1.15, 0); tree(-8.5, 11.0, 1.3, 1)
    # tea stall in the gap: counter, red felt, parasol, bench
    bm = bmesh.new()
    bm_box(bm, (0, 0, 0.45), (1.8, 0.6, 0.9), 0); bm_box(bm, (0, 0, 0.92), (1.9, 0.7, 0.05), 1)
    bm_box(bm, (1.6, 0.2, 0.22), (1.2, 0.4, 0.06), 1); bm_box(bm, (1.1, 0.2, 0.1), (0.06, 0.3, 0.2), 0); bm_box(bm, (2.1, 0.2, 0.1), (0.06, 0.3, 0.2), 0)
    st = bevel(obj_from_bm("TeaStall", bm, [M_WOOD, new_mat("RedFelt", hexc("#B8322B"), 0.9)]), 0.02); st.location = (-3.6, 9.4, 0)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1.6, depth=0.5, location=(-4.1, 9.6, 2.6)); bpy.context.object.data.materials.append(M_RED)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.03, depth=2.6, location=(-4.1, 9.6, 1.3)); bpy.context.object.data.materials.append(M_WOOD)
    for k in range(4):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.05, depth=0.07, location=(-3.9 + k * 0.22, 9.3, 0.98))
        bpy.context.object.data.materials.append(M_BLACK)
    # town gate at the end of the street
    bm = bmesh.new()
    for s in (-1, 1):
        bm_box(bm, (s * 2.3, 0, 2.2), (0.42, 0.42, 4.4), 0); bm_box(bm, (s * 3.6, 0, 1.4), (2.2, 0.3, 2.8), 1)
    bm_box(bm, (0, 0, 4.1), (5.6, 0.36, 0.36), 0); bm_box(bm, (0, 0, 3.4), (4.6, 0.26, 0.26), 0)
    gable_roof(bm, 6.0, 1.6, 4.4, 1.0, 0.4, 2)
    for s in (-1, 1):
        bm_box(bm, (s * 1.55, -0.7, 1.6), (1.4, 0.1, 3.2), 0, rz=s * 0.9)
    gt = bevel(obj_from_bm("TownGate", bm, [M_DWOOD, M_PLASTER[2], M_TILE]), 0.03); gt.location = (0, 25.5, 0)
    lantern(-2.3, 25.0, 3.0, energy=20); lantern(2.3, 25.0, 3.0, energy=20)
    for (tx, ty) in ((-3.5, 32), (3.0, 34), (-6, 38), (6.5, 31), (0.5, 44)):
        tree(tx, ty, random.uniform(1.1, 1.5))
    # Gus-style density: paper-lantern strings, banners, barrels, crates, bamboo
    for yy, zz in ((6.5, 4.5), (12.5, 4.6), (18.5, 4.5)):
        lantern_string(-4.7, 4.7, yy, zz, n=10, sag=0.5)
    for k, (xx, yy) in enumerate(((-4.15, 2.6), (4.15, 5.2), (-4.15, 13.8), (4.15, 11.2), (-4.15, 19.6), (4.15, 17.6))):
        nobori(xx, yy, 0.0, k, h=3.4, face_x=False)
    for (xx, yy) in ((-4.4, 4.2), (4.45, 8.3), (4.4, 14.4), (-4.45, 16.4), (4.4, 21.0)):
        barrel(xx, yy, 0.0, random.uniform(0.85, 1.05))
    crate_stack(4.2, 2.4, 0.0, math.pi / 2); crate_stack(-4.3, 21.6, 0.0, -math.pi / 2)
    for xx in (-4.4, 4.4):
        bamboo_clump(xx, 24.6, 7, 6.5, spread=0.5)
    stone_lantern(-3.4, 24.4, 0.0); stone_lantern(3.4, 24.4, 0.0)
    for (tx, ty) in ((-5.2, 27.5), (5.6, 28.5)):
        tree(tx, ty, 1.2, 4)
    # skyline: pagoda, far roofs, hills
    pagoda(9, 78, 1.0)
    for i in range(16):
        bm = bmesh.new(); wd = random.uniform(5, 8); bm_box(bm, (0, 0, 2.5), (wd, 6, 5), 0); gable_roof(bm, wd, 6, 5, 1.6, 0.5, 1)
        o = obj_from_bm("FarRoof", bm, [M_PLASTER[i % 3], M_TILE]); o.location = (random.uniform(-40, 40), random.uniform(40, 90), random.uniform(0, 3))
        o.rotation_euler.z = random.choice([0, math.pi / 2]) + random.uniform(-0.1, 0.1)
    for i in range(30):
        tree(random.uniform(-50, 50), random.uniform(45, 110), random.uniform(1.3, 2.2), z=random.uniform(0, 3))
    mountains(0, 40)
    for c, s in (((-60, 190, 60), 18), ((60, 200, 72), 15), ((10, 160, 40), 9), ((130, 150, 55), 12), ((-120, 150, 48), 13)):
        cloud(c, s)
    for i in range(140):                                        # leaves lying on the street
        bm = bmesh.new(); v = [bm.verts.new(p) for p in ((0, -0.07, 0), (0.035, 0, 0), (0, 0.07, 0), (-0.035, 0, 0))]; bm.faces.new(v)
        o = obj_from_bm("FloorLeaf", bm, [random.choice(M_LEAF)])
        o.location = (random.uniform(-4, 4), random.uniform(-8, 26), 0.004); o.rotation_euler.z = random.uniform(0, 6.3); o.scale = (1.4,) * 3

# ================================================================== SET 2: the red arched bridge at sunrise
def deck_z(x):
    return 0.35 + 2.25 * max(0.0, 1 - (x / 12.0) ** 2)

with SetBuild("bridge"):
    bm = bmesh.new(); N = 48; prev = None
    for i in range(N + 1):
        x = -13 + 26 * i / N; z = deck_z(x)
        ring = [bm.verts.new((x, y, z + dz)) for y, dz in ((-1.35, 0), (1.35, 0), (1.35, -0.3), (-1.35, -0.3))]
        if prev:
            for a in range(4):
                f = bm.faces.new((prev[a], ring[a], ring[(a + 1) % 4], prev[(a + 1) % 4])); f.material_index = 0 if a == 0 else 1
        prev = ring
    dk = obj_from_bm("BridgeDeck", bm, [planks("BridgePlanks", "#8A6440", "#7A5634", 0.45, 1.2), M_RED])
    bm = bmesh.new()
    xs = [-12 + k for k in range(25)]
    for y in (-1.3, 1.3):
        for x in xs:
            z = deck_z(x); bm_box(bm, (x, y, z + 0.5), (0.12, 0.12, 1.0), 0)
            if abs(x) == 12:
                bm_box(bm, (x, y, z + 1.08), (0.18, 0.18, 0.16), 1)
        for a, b_ in zip(xs, xs[1:]):
            za, zb = deck_z(a) + 0.95, deck_z(b_) + 0.95; L = math.hypot(b_ - a, zb - za); ang = math.atan2(zb - za, b_ - a)
            bm_box(bm, ((a + b_) / 2, y, (za + zb) / 2), (L + 0.02, 0.10, 0.09), 0, ry=-ang)
            za2, zb2 = za - 0.55, zb - 0.55
            bm_box(bm, ((a + b_) / 2, y, (za2 + zb2) / 2), (L + 0.02, 0.06, 0.06), 0, ry=-ang)
    for x in (-8.0, -4.0, 4.0, 8.0):
        for y in (-1.0, 1.0):
            bm_box(bm, (x, y, (deck_z(x) - 2.2) / 2), (0.32, 0.32, deck_z(x) + 2.2), 0)
    rail = bevel(obj_from_bm("BridgeRails", bm, [M_RED, M_GOLD]), 0.015)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 40, -1.0)); wt = bpy.context.object; wt.name = "River"; wt.scale = (24, 420, 1)
    wt.data.materials.append(water())
    bpy.ops.object.lightprobe_add(type="PLANE", location=(0, 10, -0.995)); bpy.context.object.scale = (12, 40, 1)
    M_GRASS = new_mat("BankGrass", hexc("#8E9A4A"), 0.85)
    M_BANKSTONE = stone_floor("BankStone", "#9A8A7A", "#B4A28E", "#5E5248", 1.2)
    for s in (-1, 1):
        bpy.ops.mesh.primitive_plane_add(size=1, location=(s * 41, 40, 0.3)); g = bpy.context.object; g.scale = (58, 420, 1); g.data.materials.append(M_GRASS)
        bpy.ops.mesh.primitive_plane_add(size=1, location=(s * 15, 0, 0.31)); p_ = bpy.context.object; p_.scale = (8, 9, 1); p_.data.materials.append(M_BANKSTONE)
        bm = bmesh.new(); bm_box(bm, (s * 12.0, 40, -0.35), (0.6, 420, 1.3), 0); obj_from_bm("Embankment", bm, [M_BANKSTONE])
        for k in range(10):
            tree(s * random.uniform(14, 22), random.uniform(-25, 90), random.uniform(1.1, 1.6), z=0.3)
        lantern(s * 12.0, -1.6, 1.3, M_LANT_W, energy=12, color="#FFC066", r=0.17)
        lantern(s * 12.0, 1.6, 1.3, M_LANT_W, energy=12, color="#FFC066", r=0.17)
    pagoda(-28, 120, 1.1)
    for i in range(12):
        bm = bmesh.new(); wd = random.uniform(5, 8); bm_box(bm, (0, 0, 2.5), (wd, 6, 5), 0); gable_roof(bm, wd, 6, 5, 1.6, 0.5, 1)
        o = obj_from_bm("FarRoof", bm, [M_PLASTER[i % 3], M_TILE]); o.location = (random.choice([-1, 1]) * random.uniform(16, 50), random.uniform(60, 140), 0.3)
    for i in range(30):
        tree(random.choice([-1, 1]) * random.uniform(15, 60), random.uniform(90, 200), random.uniform(1.5, 2.5), z=0.3)
    mountains(0, 60, 1.3)
    for c, s in (((-90, 220, 55), 18), ((70, 230, 70), 15), ((10, 190, 38), 9), ((150, 180, 50), 12)):
        cloud(c, s)
    # Gus-style density on the banks: stone lanterns, banners, bamboo, yellow + orange trees, rocks, moored boats
    for sx in (-1, 1):
        for yy in (-2.6, 2.6):
            stone_lantern(sx * 13.6, yy, 0.3, 1.1)
        for k, yy in enumerate((-4.0, 4.2)):
            nobori(sx * 13.0, yy, 0.3, k + (sx > 0), h=3.6)
        bamboo_clump(sx * 16.5, 7.0, 9, 7.0, z=0.3, spread=0.8); bamboo_clump(sx * 19.0, 16.0, 8, 6.5, z=0.3, spread=0.8)
        for k in range(6):
            tree(sx * random.uniform(14.5, 20), random.uniform(10, 45), random.uniform(1.1, 1.5), mi=random.choice([3, 4, 5]), z=0.3)
        for yy in range(8, 70, 9):
            rocks(sx * 11.3, yy + random.uniform(-2, 2), -0.75, 3, 0.9)
    boat(-6.5, 16.0, -1.0, 0.15); boat(7.0, 26.0, -1.0, -0.2); boat(-3.0, 34.0, -1.0, 0.4)
    for xx in (-9.5, -5.5, 5.5, 9.5):                                   # paper-lantern posts on the far rail
        zz = deck_z(xx)
        bm = bmesh.new(); _cyl(bm, 0, 0, 0, 0.05, 2.1, 0, 8); bm_box(bm, (0, 0, 2.12), (0.36, 0.36, 0.05), 0)
        obj_from_bm("LanternPost", bm, [M_DWOOD]).location = (xx, 1.45, zz)
        lantern(xx, 1.45, zz + 1.85, M_LANT_W, light=False, r=0.16)
    for sx in (-1, 1):                                                  # big maples leaning over the water, behind the deck
        for yy, mi in ((7.5, 0), (13.0, 4), (19.0, 1)):
            tree(sx * random.uniform(11.0, 12.5), yy, random.uniform(1.5, 1.9), mi=mi, z=0.3)
    mist = haze_box("RiverMist", (0, 60, -0.2), (24, 260, 2.6), density=0.0002 if QUAD else 0.0035, color="#FFE8D0", aniso=0.1 if QUAD else 0.55)   # user 2026-12-18: less sunrise glow, clearer water

# ================================================================== SET 3: the old master's tea room at night
M_TATAMI = tatami()
M_SHOJI = paper("ShojiMoon", "#8FA8FF", 1.2)
with SetBuild("tearoom"):
    bm = bmesh.new()
    bm_box(bm, (0, 2.5, -0.05), (6.4, 6.4, 0.1), 0)                             # floor (tatami)
    bm_box(bm, (0, 2.5, 2.75), (6.4, 6.4, 0.1), 1)                              # ceiling
    for k in range(-3, 4):
        bm_box(bm, (k * 0.9, 2.5, 2.68), (0.08, 6.4, 0.08), 1)
    # back wall (y=5.2) and left wall (x=-3) are shoji, lit blue from the moon outside
    def shoji(cx, cy, w, h, along_x=True):
        bm_box(bm, (cx, cy, h / 2), (w if along_x else 0.03, 0.03 if along_x else w, h), 3)
        nx = int(w / 0.45); nz = int(h / 0.4)
        for i in range(nx + 1):
            o = -w / 2 + i * w / nx
            bm_box(bm, (cx + o, cy, h / 2) if along_x else (cx, cy + o, h / 2), (0.035, 0.06, h) if along_x else (0.06, 0.035, h), 2)
        for j in range(nz + 1):
            bm_box(bm, (cx, cy, j * h / nz) if along_x else (cx, cy, j * h / nz), (w, 0.06, 0.035) if along_x else (0.06, w, 0.035), 2)
    shoji(-0.9, 5.2, 4.2, 2.3); shoji(-3.1, 2.5, 5.2, 2.3, along_x=False)
    bm_box(bm, (0, 5.2, 2.5), (6.4, 0.15, 0.4), 1); bm_box(bm, (-3.1, 2.5, 2.5), (0.15, 6.4, 0.4), 1)
    # tokonoma alcove on the right of the back wall, plaster right wall, front wall behind the camera
    bm_box(bm, (2.25, 5.35, 1.35), (1.9, 0.1, 2.7), 4); bm_box(bm, (2.25, 5.0, 0.08), (1.9, 0.7, 0.16), 2)
    bm_box(bm, (1.25, 5.0, 1.35), (0.14, 0.7, 2.7), 2)
    bm_box(bm, (3.15, 2.5, 1.35), (0.1, 6.4, 2.7), 4)
    bm_box(bm, (0, -0.9, 1.35), (6.4, 0.1, 2.7), 4)
    for x in (-3.05, 3.05):
        for y in (-0.8, 5.15):
            bm_box(bm, (x, y, 1.35), (0.14, 0.14, 2.7), 2)
    tr = obj_from_bm("TeaRoom", bm, [M_TATAMI, planks("Ceiling", "#5A3E28", "#4E3622", 0.7), M_DWOOD, M_SHOJI, plaster("ClayWall", "#C9B28A", 0.18)])
    # sunken hearth + andon lantern
    bm = bmesh.new(); bm_box(bm, (0, 0, 0.03), (0.9, 0.9, 0.06), 0); bm_box(bm, (0, 0, 0.035), (0.7, 0.7, 0.06), 1)
    obj_from_bm("Hearth", bm, [M_DWOOD, new_mat("Ash", hexc("#5A5450"), 0.9)]).location = (1.7, 3.9, 0)
    bm = bmesh.new()
    for sx in (-1, 1):
        for sy in (-1, 1):
            bm_box(bm, (sx * 0.17, sy * 0.17, 0.42), (0.04, 0.04, 0.84), 0)
    bm_box(bm, (0, 0, 0.5), (0.32, 0.32, 0.55), 1)
    obj_from_bm("Andon", bm, [M_DWOOD, M_LANT_W]).location = (2.5, 4.3, 0)
    ld = bpy.data.lights.new("AndonLight", "POINT"); ld.energy = 140; ld.color = hexc("#FFB060"); ld.shadow_soft_size = 0.2
    ld.use_custom_distance = True; ld.cutoff_distance = 14
    al = link(bpy.data.objects.new("AndonLight", ld)); al.location = (2.5, 4.3, 0.55)
    ld2 = bpy.data.lights.new("RoomWarm", "AREA"); ld2.energy = 90; ld2.color = hexc("#FFC488"); ld2.size = 2.0
    ld2.use_custom_distance = True; ld2.cutoff_distance = 14; ld2.use_shadow = False   # v5 one-key rule: fills cast no shadow
    rw = link(bpy.data.objects.new("RoomWarm", ld2)); rw.location = (0.6, 1.0, 2.55)
    ld3 = bpy.data.lights.new("MoonFill", "AREA"); ld3.energy = 60; ld3.color = hexc("#8FA8FF"); ld3.size = 3.0
    ld3.use_custom_distance = True; ld3.cutoff_distance = 14; ld3.use_shadow = False
    mf = link(bpy.data.objects.new("MoonFill", ld3)); mf.location = (-2.6, 3.5, 1.6); mf.rotation_euler = (0, math.radians(-90), 0)
TEA_LIGHTS = (al, rw, mf)

# ================================================================== SET 4: the lord's hall (warm flashback)
with SetBuild("hall"):
    bm = bmesh.new()
    bm_box(bm, (0, 3, -0.05), (9, 9, 0.1), 0); bm_box(bm, (0, 3, 4.05), (9, 9, 0.1), 3)
    bm_box(bm, (0.6, 5.0, 0.17), (5.0, 3.2, 0.34), 1); bm_box(bm, (0.6, 3.38, 0.17), (5.04, 0.06, 0.36), 4)
    for k in range(6):                                                         # gold folding screen
        x = -2.5 + k * 1.2
        bm_box(bm, (x, 6.6 + (0.08 if k % 2 else 0), 1.6), (1.2, 0.06, 2.6), 2, rz=(0.12 if k % 2 else -0.12))
        bm_box(bm, (x, 6.55 + (0.08 if k % 2 else 0), 2.92), (1.2, 0.08, 0.06), 4, rz=(0.12 if k % 2 else -0.12))
    bm_box(bm, (0, 7.0, 2.0), (9, 0.1, 4), 3)
    for s in (-1, 1):
        bm_box(bm, (s * 4.4, 3, 2.0), (0.1, 9, 4), 3)
        for y in (1.0, 4.0, 6.8):
            bm_box(bm, (s * 3.6, y, 2.0), (0.32, 0.32, 4.0), 1)
    bm_box(bm, (0, -1.4, 2.0), (9, 0.1, 4), 3)
    hl = obj_from_bm("Hall", bm, [planks("HallFloor", "#5A3420", "#4E2C1A", 0.15, 1.0), M_RED,
                                  new_mat("GoldScreen", hexc("#E8BE58"), 0.35, hexc("#E8BE58"), 0.25, metal=0.7), M_DWOOD, M_BLACK])
    bm = bmesh.new(); bm_box(bm, (0, 0, 0.35), (0.9, 0.3, 0.06), 0); bm_box(bm, (-0.35, 0, 0.2), (0.06, 0.3, 0.4), 0); bm_box(bm, (0.35, 0, 0.2), (0.06, 0.3, 0.4), 0)
    obj_from_bm("SwordStand", bm, [M_BLACK]).location = (2.4, 5.6, 0.34)
    for k_, (x, e) in enumerate(((-2.0, 220), (2.6, 220))):
        ld = bpy.data.lights.new("HallWarm", "POINT"); ld.energy = e; ld.color = hexc("#FFB868"); ld.shadow_soft_size = 0.4
        ld.use_custom_distance = True; ld.cutoff_distance = 16
        ld.use_shadow = k_ == 0                  # v5 one-key rule: one shadow direction per place; the second lamp only fills
        link(bpy.data.objects.new("HallWarm", ld)).location = (x, 2.0, 3.2)
    lantern(-3.2, 5.8, 2.4, M_LANT_W, energy=60, color="#FFB060", r=0.22)
    lantern(3.2, 1.0, 2.4, M_LANT_W, energy=60, color="#FFB060", r=0.22)

# ------------------------------------------------------------------ v6: real Poly Haven textures on our set materials
# (the photo gives grain, chips and relief; our colours stay: luminance x our hex, Mr. Quad's tex_mat idea)
RETEX = [  # material name prefix -> (texture, metres per tile, contrast, bump, roughness)
    ("WetStone", "stone_pavers", 2.2, 0.45, 0.5, 0.3), ("BankStone", "japanese_stone_wall", 1.6, 0.55, 0.6, 0.85),
    ("LanternStone", "japanese_stone_wall", 0.9, 0.5, 0.5, 0.85),
    ("Plaster", "clay_plaster", 1.6, 0.40, 0.35, 0.85), ("ClayWall", "clay_plaster", 1.6, 0.40, 0.35, 0.85),
    ("HallFloor", "hinoki_planks", 1.4, 0.45, 0.25, None), ("Ceiling", "hinoki_planks", 1.4, 0.4, 0.2, None),
    ("BridgePlanks", "weathered_planks", 1.6, 0.55, 0.5, 0.75),
    ("Wood", "japanese_cedar_planks", 1.2, 0.55, 0.35, None), ("DarkWood", "japanese_cedar_planks", 1.2, 0.5, 0.35, None),
    ("RoofTile", "clay_roof_tiles", 1.4, 0.45, 0.6, None), ("Tatami", "tatami_mat", 0.9, 0.35, 0.3, None),
    ("RedLacquer", "lacquered_cherry_wood", 1.0, 0.25, 0.1, None), ("BlackLacquer", "lacquered_cherry_wood", 1.0, 0.2, 0.08, None),
    ("Bark", "japanese_cedar_bark", 1.0, 0.65, 0.8, 0.9), ("Bamboo", "bamboo_veneer", 0.5, 0.25, 0.1, None),
]
if QUAD:
    _done = []
    for m in list(bpy.data.materials):
        for pre, tex, size, con, bmp, rgh in RETEX:
            if m.name.startswith(pre) and not m.name.startswith(("BambooLeaves", "BambooNode")):
                if quadlook.retexture(m, tex, size=size, contrast=con, bump=bmp, rough=rgh):
                    _done.append(f"{m.name}<-{tex}")
                break
    print("RETEX", len(_done), _done, flush=True)

# ------------------------------------------------------------------ falling leaves (street and bridge), keyed every 0.25 s
LEAF_ME = bpy.data.meshes.new("leaf"); _bm = bmesh.new()
_bm.faces.new([_bm.verts.new(p) for p in ((0, -0.07, 0), (0.035, 0, 0), (0, 0.07, 0), (-0.035, 0, 0))]); _bm.to_mesh(LEAF_ME); _bm.free()
LEAF_ME.materials.append(M_LEAF[0])
FALL = []
for place, n, box, zr in (("street", 40, (-4, 4, 3, 16), (1.5, 6.5)), ("bridge", 40, (-6, 6, 1.0, 7), (2.5, 7.5))):
    for i in range(n):
        o = link(bpy.data.objects.new("FallLeaf", LEAF_ME))
        o.material_slots[0].link = "OBJECT"; o.material_slots[0].material = random.choice(M_LEAF)
        o.scale = (1.5,) * 3
        x0, y0, z0 = random.uniform(box[0], box[1]), random.uniform(box[2], box[3]), random.uniform(*zr)
        fall, ph, wv, dx = random.uniform(0.35, 0.7), random.uniform(0, 6.3), random.uniform(1.4, 2.6), random.uniform(0.25, 0.6)
        period = (z0 - 0.0) / fall
        t = -0.5
        while t <= DUR + 0.5:
            u = (t + random.uniform(0, 0) + ph) % period
            z = max(0.01, z0 - fall * u) + (deck_z(x0) if place == "bridge" else 0)
            p = W(place, (x0 + dx * (u % 4) + 0.35 * math.sin(wv * t + ph), y0 + 0.25 * math.cos(wv * 0.8 * t + ph), z))
            o.location = p
            o.rotation_euler = (1.2 * math.sin(wv * t + ph), 0.9 * math.cos(wv * t), ph + 1.5 * t)
            o.keyframe_insert("location", frame=F(t)); o.keyframe_insert("rotation_euler", frame=F(t))
            t += 0.25
        FALL.append(o)

# ---- v4 leaf litter on the ground (Gus streets are covered in fallen leaves): one mesh per place, many small leaves
def litter(place, n, xr, yr, zf=lambda x: 0.0, seed=5, name="Litter"):
    rnd = random.Random(seed); bm = bmesh.new()
    for i in range(n):
        x, y = rnd.uniform(*xr), rnd.uniform(*yr); z = zf(x) + 0.006 + rnd.uniform(0, 0.004)
        a = rnd.uniform(0, 6.28); sz = rnd.uniform(0.07, 0.13); ca, sa = math.cos(a), math.sin(a)
        pts = [(0, -sz, 0), (sz * 0.5, 0, 0), (0, sz, 0), (-sz * 0.5, 0, 0)]
        f = bm.faces.new([bm.verts.new((x + px * ca - py * sa, y + px * sa + py * ca, z)) for px, py, _ in pts])
        f.material_index = rnd.randrange(len(M_LEAF))
    o = obj_from_bm(name + "_" + place, bm, M_LEAF)
    o0, yaw = PLACES[place]; o.location = o0; o.rotation_euler = (0, 0, yaw)
    return o
litter("street", 900, (-3.9, 3.9), (-1.0, 26.0))
litter("bridge", 260, (-11.5, 11.5), (-1.25, 1.25), zf=deck_z, seed=7)

# ------------------------------------------------------------------ camera rig (our engine)
cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 26; cam_d.sensor_width = 36; cam_d.clip_start = 0.05; cam_d.clip_end = 2000
cam = link(bpy.data.objects.new("Cam", cam_d)); sc.camera = cam
tgt = link(bpy.data.objects.new("CamTarget", None))
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
cam_shk = link(bpy.data.objects.new("CamShake", None)); cam.parent = cam_shk; tgt.parent = cam_shk   # v7: impact jolts ride on top
def cam_jolt(t, amp=0.10, side=1.0):
    """Rick-style impact: the whole view slams down and bounces back in a few frames (decaying), then is still."""
    f0 = F(t); cam_shk.location = (0, 0, 0); cam_shk.keyframe_insert("location", frame=f0 - 1)
    for i, (z, x) in enumerate(((-1.0, 0.45), (0.70, -0.35), (-0.45, 0.25), (0.28, -0.15), (-0.16, 0.08), (0.08, -0.04), (-0.03, 0.0), (0.0, 0.0))):
        cam_shk.location = (x * amp * side, 0, z * amp); cam_shk.keyframe_insert("location", frame=f0 + i * (1 if i < 5 else 2))
    for fc in cam_shk.animation_data.action.fcurves:
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
focus = link(bpy.data.objects.new("Focus", None))
cam_d.dof.use_dof = True; cam_d.dof.focus_object = focus; cam_d.dof.aperture_fstop = 6.3

# ------------------------------------------------------------------ lit cards (as build_scene.py, + a per-object tint)
CARD_LIT = dict(key=(1.0, 0.90, 0.78), shade=(0.36, 0.38, 0.52), rim=(1.0, 0.58, 0.30), rim_amt=0.35, bias=0.08, ramp=(0.35, 0.80), gain=1.2)
if A["pop"] == "1":
    CARD_LIT.update(shade=(0.74, 0.74, 0.88), ramp=(0.02, 0.50), gain=1.35, gain_skin=1.6, rim_amt=0.22)
# Gus look: violet (not grey) on the side away from the light, a clearer edge, and light that also comes a little from above
CARD_LIT.update(shade=(0.58, 0.52, 0.86), shade_skin=(0.45, 0.37, 0.86), ramp=(0.26, 0.62), up=0.55)
_mat_cache = {}; _parts = {}

def parts(d):
    if d not in _parts:
        _parts[d] = json.load(open(os.path.join(d, "parts.json")))
    return _parts[d]

def card_mat(d, name, shadow_only=False):
    k = (d, name, shadow_only)
    if k in _mat_cache:
        return _mat_cache[k]
    m = bpy.data.materials.new(("SH_" if shadow_only else "C_") + os.path.basename(d) + "_" + name); m.use_nodes = True
    m.surface_render_method = "DITHERED"; m.use_transparent_shadow = True
    n, l = nodes(m); n.clear()
    img = bpy.data.images.load(os.path.join(d, name + ".png"), check_existing=True); img.alpha_mode = "STRAIGHT"
    tx = n.new("ShaderNodeTexImage"); tx.image = img; tx.interpolation = "Cubic"
    tr = n.new("ShaderNodeBsdfTransparent"); mix = n.new("ShaderNodeMixShader"); out = n.new("ShaderNodeOutputMaterial")
    l.new(tx.outputs["Alpha"], mix.inputs[0]); l.new(tr.outputs[0], mix.inputs[1])
    if shadow_only:
        dif = n.new("ShaderNodeBsdfDiffuse"); l.new(dif.outputs[0], mix.inputs[2])
    else:
        nname = "head" if name.startswith("face_") else name
        npath = os.path.join(d, nname + "_n.png")
        tint = n.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs["Factor"].default_value = 1.0
        skin = name == "head" or name.startswith("face_")
        em = n.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = CARD_LIT.get("gain_skin" if skin else "gain", CARD_LIT["gain"])
        oi = n.new("ShaderNodeObjectInfo")                                   # per-object tint (keyed per shot: night, flashback, silhouette)
        tint2 = n.new("ShaderNodeMix"); tint2.data_type = "RGBA"; tint2.blend_type = "MULTIPLY"; tint2.inputs["Factor"].default_value = 1.0
        l.new(tx.outputs["Color"], tint.inputs["A"]); l.new(tint.outputs["Result"], tint2.inputs["A"]); l.new(oi.outputs["Color"], tint2.inputs["B"])
        l.new(tint2.outputs["Result"], em.inputs["Color"]); l.new(em.outputs[0], mix.inputs[2])
        if QUAD:   # v6 (Mr. Quad's card): glow + a real matte surface, so lanterns, bounce light and cast shadows land on
            # the characters and they sit IN the world; the glow keeps faces readable and never lets them go black
            em.inputs["Strength"].default_value *= float(A.get("cardglow", 0.72))
            lm = n.new("ShaderNodeMix"); lm.data_type = "RGBA"; lm.blend_type = "MULTIPLY"; lm.inputs["Factor"].default_value = 1.0
            l.new(tint2.outputs["Result"], lm.inputs["A"]); lm.inputs["B"].default_value = (float(A.get("cardlit", 0.55)),) * 3 + (1,)
            dfs = n.new("ShaderNodeBsdfDiffuse"); l.new(lm.outputs["Result"], dfs.inputs["Color"])
            add = n.new("ShaderNodeAddShader"); l.new(em.outputs[0], add.inputs[0]); l.new(dfs.outputs[0], add.inputs[1])
            l.new(add.outputs[0], mix.inputs[2])
        if not os.path.exists(npath):
            tint.inputs["B"].default_value = (*CARD_LIT["key"], 1)
        else:
            nim = bpy.data.images.load(npath, check_existing=True); nim.colorspace_settings.name = "Non-Color"
            ntx = n.new("ShaderNodeTexImage"); ntx.image = nim; ntx.interpolation = "Cubic"
            nm = n.new("ShaderNodeNormalMap"); nm.space = "TANGENT"; l.new(ntx.outputs["Color"], nm.inputs["Color"])
            geo = n.new("ShaderNodeNewGeometry")
            def vm(op, a=None, b=None, s=None):
                v = n.new("ShaderNodeVectorMath"); v.operation = op
                if a is not None: (l.new(a, v.inputs[0]) if not isinstance(a, tuple) else setattr(v.inputs[0], "default_value", a))
                if b is not None: (l.new(b, v.inputs[1]) if not isinstance(b, tuple) else setattr(v.inputs[1], "default_value", b))
                if s is not None: (l.new(s, v.inputs[3]) if not isinstance(s, float) else setattr(v.inputs[3], "default_value", s))
                return v
            ng = geo.outputs["True Normal"]; S = tuple(SUN_DIR)
            sd = vm("DOT_PRODUCT", S, ng); sn = vm("SCALE", ng, None, sd.outputs["Value"]); sp = vm("SUBTRACT", S, sn.outputs[0])
            spn = vm("NORMALIZE", sp.outputs[0]); bb = CARD_LIT["bias"]
            k1 = vm("SCALE", spn.outputs[0], None, float(math.sqrt(1 - bb * bb))); k2 = vm("SCALE", ng, None, float(bb))
            key0 = vm("ADD", k1.outputs[0], k2.outputs[0])
            keyu = vm("ADD", key0.outputs[0], (0.0, 0.0, CARD_LIT.get("up", 0.0)))
            key = vm("NORMALIZE", keyu.outputs[0]); nd = vm("DOT_PRODUCT", nm.outputs["Normal"], key.outputs[0])
            half = n.new("ShaderNodeMath"); half.operation = "MULTIPLY_ADD"
            l.new(nd.outputs["Value"], half.inputs[0]); half.inputs[1].default_value = 0.5; half.inputs[2].default_value = 0.5
            rp = n.new("ShaderNodeMapRange"); rp.interpolation_type = "SMOOTHSTEP"
            l.new(half.outputs[0], rp.inputs["Value"]); rp.inputs["From Min"].default_value = CARD_LIT["ramp"][0]; rp.inputs["From Max"].default_value = CARD_LIT["ramp"][1]
            L = n.new("ShaderNodeMix"); L.data_type = "RGBA"
            if skin:                                   # v4: a backlit face never goes all violet (Gus faces stay white)
                fl_ = n.new("ShaderNodeMath"); fl_.operation = "MAXIMUM"; fl_.inputs[1].default_value = CARD_LIT.get("skin_floor", 0.5)
                l.new(rp.outputs["Result"], fl_.inputs[0]); l.new(fl_.outputs[0], L.inputs["Factor"])
            else:
                l.new(rp.outputs["Result"], L.inputs["Factor"])
            L.inputs["A"].default_value = (*CARD_LIT["shade_skin" if skin and "shade_skin" in CARD_LIT else "shade"], 1); L.inputs["B"].default_value = (*CARD_LIT["key"], 1)
            en = vm("DOT_PRODUCT", nm.outputs["Normal"], ng)
            e1 = n.new("ShaderNodeMath"); e1.operation = "SUBTRACT"; e1.inputs[0].default_value = 1.0; l.new(en.outputs["Value"], e1.inputs[1]); e1.use_clamp = True
            e2 = n.new("ShaderNodeMath"); e2.operation = "POWER"; l.new(e1.outputs[0], e2.inputs[0]); e2.inputs[1].default_value = 1.5
            inv = n.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0; l.new(rp.outputs["Result"], inv.inputs[1])
            e3 = n.new("ShaderNodeMath"); e3.operation = "MULTIPLY"; l.new(e2.outputs[0], e3.inputs[0]); l.new(inv.outputs[0], e3.inputs[1])
            e4 = n.new("ShaderNodeMath"); e4.operation = "MULTIPLY"; l.new(e3.outputs[0], e4.inputs[0]); e4.inputs[1].default_value = CARD_LIT["rim_amt"]
            rim = n.new("ShaderNodeMix"); rim.data_type = "RGBA"; rim.blend_type = "ADD"
            l.new(e4.outputs[0], rim.inputs["Factor"]); l.new(L.outputs["Result"], rim.inputs["A"]); rim.inputs["B"].default_value = (*CARD_LIT["rim"], 1)
            l.new(rim.outputs["Result"], tint.inputs["B"])
    l.new(mix.outputs[0], out.inputs["Surface"])
    _mat_cache[k] = m
    return m

CARD_OBJS = []
def tail_card(d, parent, at, y_off, shadow_only, objname, rows=14):
    """The coat's back panel as a strip that can bend: shape keys swingR / swingL (flare to one side) and ripple."""
    P = parts(d)["parts"]; x0, x1, z0, z1 = P["coat_tail"]["rect"]; px, pz = P["coat_tail"]["pivot"]
    bm = bmesh.new(); uv = bm.loops.layers.uv.new(); grid = []
    for r in range(rows + 1):
        v = 1 - r / rows; z = z0 + (z1 - z0) * v
        grid.append([bm.verts.new((x - px, 0, z - pz)) for x in (x0, (x0 + x1) / 2, x1)])
    for r in range(rows):
        for c_ in range(2):
            f = bm.faces.new((grid[r + 1][c_], grid[r + 1][c_ + 1], grid[r][c_ + 1], grid[r][c_]))
            for lp in f.loops:
                lp[uv].uv = ((lp.vert.co.x + px - x0) / (x1 - x0), (lp.vert.co.z + pz - z0) / (z1 - z0))
    me = bpy.data.meshes.new(objname); bm.to_mesh(me); bm.free(); me.materials.append(card_mat(d, "coat_tail", shadow_only))
    o = link(bpy.data.objects.new(objname, me)); o.parent = parent; o.location = (at[0], y_off, at[1])
    L = max(1e-3, pz - z0)
    o.shape_key_add(name="Basis")
    for nm, sx in (("swingR", 1), ("swingL", -1), ("ripple", 0)):
        k = o.shape_key_add(name=nm)
        for i, v in enumerate(me.vertices):
            u = max(0.0, -v.co.z / L)                      # 0 at the waist, 1 at the hem
            if sx:
                k.data[i].co = (v.co.x + sx * 0.80 * L * u ** 1.8, v.co.y, v.co.z + 0.20 * L * u ** 2.2)
            else:
                k.data[i].co = (v.co.x + 0.05 * L * math.sin(u * 2 * math.pi) * u, v.co.y, v.co.z + 0.02 * L * u)
    if shadow_only:
        o.visible_camera = False; o.visible_diffuse = False; o.visible_glossy = False
        o.visible_transmission = False; o.visible_volume_scatter = False
    else:
        o.visible_shadow = False; CARD_OBJS.append(o)
    return o

def card(d, name, parent, at, y_off, shadow_only=False, objname=None, rows=1):
    P = parts(d)["parts"]
    x0, x1, z0, z1 = P[name]["rect"]; px, pz = P[name]["pivot"]
    bm = bmesh.new(); uv = bm.loops.layers.uv.new()
    grid = [[bm.verts.new((x - px, 0, z - pz)) for x in (x0, (x0 + x1) / 2, x1)] for z in np.linspace(z0, z1, rows + 1)] if rows > 1 else None
    if grid is None:
        vs = [bm.verts.new((x - px, 0, z - pz)) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))]
        f = bm.faces.new(vs)
        for lp, (u, v) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            lp[uv].uv = (u, v)
    else:                                       # v7: a strip that an armature can bend (arms)
        for r in range(rows):
            for c_ in range(2):
                f = bm.faces.new((grid[r][c_], grid[r][c_ + 1], grid[r + 1][c_ + 1], grid[r + 1][c_]))
                for lp in f.loops:
                    co = lp.vert.co; lp[uv].uv = ((co.x + px - x0) / (x1 - x0), (co.z + pz - z0) / (z1 - z0))
    nm = objname or name
    me = bpy.data.meshes.new(nm); bm.to_mesh(me); bm.free(); me.materials.append(card_mat(d, name, shadow_only))
    o = link(bpy.data.objects.new(nm, me)); o.parent = parent; o.location = (at[0], y_off, at[1])
    if shadow_only:
        o.visible_camera = False; o.visible_diffuse = False; o.visible_glossy = False
        o.visible_transmission = False; o.visible_volume_scatter = False
    else:
        o.visible_shadow = False; CARD_OBJS.append(o)
    return o

# ------------------------------------------------------------------ v7 bendy arms (Mr. Quad's "one joint, a round corner")
ELB, HAND_Z = 0.19, 0.385          # elbow and hand below the shoulder (all arms are drawn the same, see draw_arms)
_ARM = {}
def arm_bones():
    if "data" not in _ARM:
        a = bpy.data.armatures.new("ArmBones"); o = link(bpy.data.objects.new("ArmBones_build", a))
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode="EDIT")
        up = a.edit_bones.new("up"); up.head = (0, 0, 0); up.tail = (0, 0, -ELB)
        fo = a.edit_bones.new("fo"); fo.head = (0, 0, -ELB); fo.tail = (0, 0, -HAND_Z); fo.parent = up; fo.use_connect = True
        bpy.ops.object.mode_set(mode="OBJECT"); bpy.data.objects.remove(o)
        _ARM["data"] = a
        _ARM["axis"] = (a.bones["fo"].matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()   # bend in the card plane
    return _ARM["data"]

def arm_rig(d, name, parent, at, y_off, sh, objname):
    """The arm card as a bendable strip on a 2-bone armature: the armature object takes the shoulder rotation (as the
    old card did), pose bone 'fo' bends the elbow. Soft weights over 9 cm make the elbow a round corner, not a kink."""
    ob = link(bpy.data.objects.new(objname, arm_bones())); ob.parent = parent; ob.location = (at[0], y_off, at[1])
    m = card(d, name, ob, (0, 0), 0.0, sh, objname=objname + "_m", rows=18)
    gu, gf = m.vertex_groups.new(name="up"), m.vertex_groups.new(name="fo")
    for v in m.data.vertices:
        w = min(1.0, max(0.0, ((-ELB + 0.045) - v.co.z) / 0.09)); w = w * w * (3 - 2 * w)
        gf.add([v.index], w, "REPLACE"); gu.add([v.index], 1 - w, "REPLACE")
    md = m.modifiers.new("arm", "ARMATURE"); md.object = ob
    if ob.pose is None:
        bpy.context.view_layer.update()          # the pose is built on the first update
    pb = ob.pose.bones["fo"]; pb.rotation_mode = "AXIS_ANGLE"; pb.rotation_axis_angle = (0.0, *_ARM["axis"])
    return ob, m

# elbow bend per pose (left, right), + = the forearm swings further out/up (same sense as the shoulder for that arm)
ELBOW = {"stand": (-0.10, -0.10), "cold": (-0.08, -0.08), "point": (-0.10, 0.0), "pointL": (0.0, -0.10), "raise": (0.35, 0.35),
         "handsup": (0.55, 0.55), "cheer": (0.15, 0.15), "shrug": (0.75, 0.75), "hold": (-0.45, -0.45), "sneak": (-0.35, -0.35),
         "bow": (-0.30, -0.30), "bowL": (-0.30, -0.30), "bowlow": (-0.25, -0.25), "whisper": (-0.10, 0.0), "offerL": (0.35, -0.10),
         "offerR": (-0.10, 0.35), "swordR": (-0.10, 0.0), "drawR": (-0.10, 0.20), "pour": (-0.45, 0.30), "splashR": (0.30, 0.10),
         "givehilt": (0.20, -0.10), "stick": (-0.10, -0.20)}

# ------------------------------------------------------------------ cast instances
POSES = {   # left arm, right arm, head tilt, lean, head drop  (left arm + = out/up, right arm - = out/up; screen left/right)
    "stand": (0.05, -0.05, 0.0, 0.0, 0.0), "point": (0.05, -1.45, 0.04, 0.03, 0.0), "pointL": (1.45, -0.05, -0.04, -0.03, 0.0),
    "raise": (0.95, -0.95, -0.05, 0.0, 0.0), "handsup": (1.25, -1.25, -0.06, 0.0, 0.0), "cheer": (2.6, -2.6, 0.06, 0.0, 0.0),
    "shrug": (0.6, -0.6, 0.14, 0.0, 0.0), "hold": (-0.30, 0.30, 0.0, 0.0, 0.0), "sneak": (-0.45, 0.45, -0.10, -0.12, 0.0),
    "bow": (-0.22, 0.22, 0.10, 0.05, 0.06), "bowL": (-0.22, 0.22, -0.10, -0.05, 0.06), "bowlow": (-0.55, 0.55, 0.0, 0.0, 0.14),
    "whisper": (0.05, 1.99, 0.14, 0.06, 0.0), "offerL": (1.0, -0.05, -0.05, -0.04, 0.0), "offerR": (0.05, -1.0, 0.05, 0.04, 0.0),
    "swordR": (0.10, -0.90, 0.0, 0.0, 0.0), "drawR": (0.12, -2.05, 0.05, 0.02, 0.0), "pour": (-0.30, -0.80, 0.05, 0.02, 0.0),
    "splashR": (0.85, -1.35, -0.06, 0.0, 0.0), "cold": (0.05, -0.05, -0.02, 0.0, 0.0), "givehilt": (1.15, -0.05, -0.08, -0.06, 0.0),
    "stick": (0.05, -0.35, 0.0, 0.0, 0.0),
}
INST = {}

class Inst:
    def __init__(self, name, cid, scale=1.0, phase=0.0):
        self.name, self.cid, self.scale = name, cid, scale
        self.d = os.path.join(TEA, cid); J = parts(self.d); self.rig = J["rig"]; P = J["parts"]
        self.has_kneel = "body_kneel" in P
        self.R = self._rig(name + "_", False); self.T = self._rig("SH_" + name + "_", True)
        R, T = self.R, self.T
        lt = R["root"].constraints.new("LOCKED_TRACK"); lt.target = cam; lt.track_axis = "TRACK_NEGATIVE_Y"; lt.lock_axis = "LOCK_Z"
        sxy = Vector((SUN_DIR.x, SUN_DIR.y)).normalized()
        T["root"].rotation_euler.z = math.atan2(sxy.x, -sxy.y)
        for kind in ("COPY_LOCATION", "COPY_SCALE"):
            c = T["root"].constraints.new(kind); c.target = R["root"]
        for k_, kinds in (("lift", ("COPY_LOCATION",)), ("bob", ("COPY_LOCATION", "COPY_ROTATION", "COPY_SCALE")), ("head_ctrl", ("COPY_LOCATION", "COPY_ROTATION")),
                          ("armL", ("COPY_ROTATION",)), ("armR", ("COPY_ROTATION",)), ("body", ("COPY_SCALE",))):
            for kind in kinds:
                c = T[k_].constraints.new(kind); c.target = R[k_]; c.owner_space = "LOCAL"; c.target_space = "LOCAL"
        self.faces = {k[5:]: card(self.d, k, R["head_ctrl"], (0, 0), -0.002, objname=f"{name}_{k}") for k in P if k.startswith("face_")}
        self.sweat = card(self.d, "sweat", R["head_ctrl"], (0.19, 1.645 - 1.32), -0.004, objname=f"{name}_sweat")
        self.lines = card(self.d, "shock_lines", R["head_ctrl"], (0.0, 1.535 - 1.32), -0.004, objname=f"{name}_lines")
        for o in (self.sweat, self.lines):
            o.scale = (0, 0, 0); o.keyframe_insert("scale", frame=F(-1))
        w_ = 2 * math.pi / (3.4 * FPS)
        for ob, path, idx, expr in ((R["body"], "scale", 2, f"1+0.007*sin(frame*{w_:.6f}+{phase})"),
                                    (R["bob"], "location", 2, f"0.004*sin(frame*{w_:.6f}+{phase + 0.6})")):
            fc = ob.driver_add(path, idx); fc.driver.type = "SCRIPTED"; fc.driver.expression = expr
        if LIFE:   # v5 moving hold: slow drift from two sines with unrelated periods (2.7 s, 4.1 s), a phase per character
            w1, w2 = 2 * math.pi / (2.7 * FPS), 2 * math.pi / (4.1 * FPS)
            for ob, idx, expr in ((R["head_ctrl"], 0, f"0.0040*sin(frame*{w1:.6f}+{phase * 1.9:.3f})+0.0025*sin(frame*{w2:.6f}+{phase:.3f})"),
                                  (R["bob"], 0, f"0.0055*sin(frame*{w2:.6f}+{phase * 1.3 + 0.4:.3f})")):
                fc = ob.driver_add("location", idx); fc.driver.type = "SCRIPTED"; fc.driver.expression = expr
        R["bob"].keyframe_insert("scale", frame=F(-1))
        self.face_log = []
        R["root"].scale = (scale,) * 3
        if LIFE and A.get("bend", "1") == "1":   # the shadow twin's elbows follow the real ones
            for k_ in ("armL", "armR"):
                c = T[k_].pose.bones["fo"].constraints.new("COPY_ROTATION"); c.target = R[k_]; c.subtarget = "fo"
                c.owner_space = "LOCAL"; c.target_space = "LOCAL"
        self.elog = []
        self.cards = [R["head"], R["body"], R["armL_m"], R["armR_m"], *self.faces.values(), self.sweat, self.lines] + ([R["body_kneel"]] if self.has_kneel else []) \
            + ([R["tail"]] if "tail" in R else [])
        self.cur_face = None
        INST[name] = self
        self.away(-1.0)
        self.set_face(-1.0, [k for k in self.faces if not k.endswith(("_bl", "_ta", "_tb"))][0])
        self.set_kneel(-1.0, False)
        self.set_tint(-1.0, (1, 1, 1))
        self.set_pose(-1.0, "stand")

    def _rig(self, prefix, sh):
        d = self.d; rig = self.rig; sx, sz = rig["shoulder"]
        root = empty(prefix + "root"); lift = empty(prefix + "lift", root); bob = empty(prefix + "bob", lift)
        r = dict(root=root, lift=lift, bob=bob)
        r["body"] = card(d, "body", bob, (0, 0), 0.0, sh, objname=prefix + "body")
        if self.has_kneel:
            r["body_kneel"] = card(d, "body_kneel", bob, (0, 0), 0.0, sh, objname=prefix + "body_kneel")
        if LIFE and A.get("bend", "1") == "1":
            r["armL"], r["armL_m"] = arm_rig(d, "arm_L", bob, (-sx, sz), -0.0040, sh, prefix + "armL")
            r["armR"], r["armR_m"] = arm_rig(d, "arm_R", bob, (sx, sz), -0.0055, sh, prefix + "armR")   # never coplanar with L
        else:
            r["armL"] = r["armL_m"] = card(d, "arm_L", bob, (-sx, sz), -0.004, sh, objname=prefix + "armL")
            r["armR"] = r["armR_m"] = card(d, "arm_R", bob, (sx, sz), -0.004, sh, objname=prefix + "armR")
        r["head_ctrl"] = empty(prefix + "head_ctrl", bob, (0, -0.007, rig["head"]))
        r["head"] = card(d, "head", r["head_ctrl"], (0, 0), 0.0, sh, objname=prefix + "head")
        if "coat_tail" in parts(d)["parts"]:
            r["tail"] = tail_card(d, bob, (0, 1.0), 0.004, sh, prefix + "tail")
        return r

    def put(self, t, pos):
        self.R["root"].location = pos; self.R["root"].keyframe_insert("location", frame=F(t))

    def away(self, t):
        self.put(t, (0, 0, -500))

    def set_face(self, t, f):
        """v5: faces are logged here and keyed once at the end by key_faces(), which adds blinks and lip sync on top."""
        self.face_log.append((t, f))
        self.cur_face = f

    def key_vals(self, t, v):
        """Key all five pose channels; the head (tilt, drop) lags the body by 2 frames (overlapping action)."""
        a_l, a_r, tilt, lean, drop = v; R = self.R; f = F(t); fh = f + (2 if LIFE else 0)
        R["armL"].rotation_euler.y = a_l; R["armL"].keyframe_insert("rotation_euler", index=1, frame=f)
        R["armR"].rotation_euler.y = a_r; R["armR"].keyframe_insert("rotation_euler", index=1, frame=f)
        R["bob"].rotation_euler.y = lean; R["bob"].keyframe_insert("rotation_euler", index=1, frame=f)
        R["head_ctrl"].rotation_euler.y = tilt; R["head_ctrl"].keyframe_insert("rotation_euler", index=1, frame=fh)
        R["head_ctrl"].location.z = self.rig["head"] - drop; R["head_ctrl"].keyframe_insert("location", index=2, frame=fh)

    def take(self, t, k=1.0):
        """Squash-and-stretch take on the whole card (volume kept: sx = 1/sqrt(sz)), pivot at the feet:
        hold, squash down 10 % 4 f before, stretch 7.5 % on the beat, settle over 8 f."""
        b = self.R["bob"]
        for tt, sz in ((t - 0.25, 1.0), (t - 0.12, 1 - 0.10 * k), (t + 0.03, 1 + 0.075 * k), (t + 0.17, 1 - 0.02 * k), (t + 0.30, 1.0)):
            b.scale = (1 / math.sqrt(sz), 1.0, sz); b.keyframe_insert("scale", frame=F(tt))

    def set_kneel(self, t, on):
        R, T = self.R, self.T
        R["lift"].location.z = -0.38 if on else 0.0; R["lift"].keyframe_insert("location", index=2, frame=F(t))
        if self.has_kneel:
            for rr in (R, T):
                rr["body"].hide_render = on; rr["body"].keyframe_insert("hide_render", frame=F(t))
                rr["body_kneel"].hide_render = not on; rr["body_kneel"].keyframe_insert("hide_render", frame=F(t))
        self.kneeling = on

    def set_pose(self, t, name, al=None, ar=None):
        a_l, a_r, tilt, lean, drop = POSES[name]
        a_l = a_l if al is None else al; a_r = a_r if ar is None else ar
        R = self.R; f = F(t)
        if hasattr(self, "elog"):
            self.elog.append(("set", t, name))
        R["armL"].rotation_euler.y = a_l; R["armL"].keyframe_insert("rotation_euler", index=1, frame=f)
        R["armR"].rotation_euler.y = a_r; R["armR"].keyframe_insert("rotation_euler", index=1, frame=f)
        R["head_ctrl"].rotation_euler.y = tilt; R["head_ctrl"].keyframe_insert("rotation_euler", index=1, frame=f)
        R["head_ctrl"].location.z = self.rig["head"] - drop; R["head_ctrl"].keyframe_insert("location", index=2, frame=f)
        R["bob"].rotation_euler.y = lean; R["bob"].keyframe_insert("rotation_euler", index=1, frame=f)
        self.arm = (a_l, a_r); self.drop = drop; self.pv = (a_l, a_r, tilt, lean, drop)

    def set_tint(self, t, rgb):
        for o in self.cards:
            o.color = (*rgb, 1); o.keyframe_insert("color", frame=F(t))

    def pop(self, which, t, on):
        o = self.sweat if which == "sweat" else self.lines
        if on:
            for tt, s in ((t, 0.0), (t + 0.08, 1.15), (t + 0.16, 1.0)):
                o.scale = (s,) * 3; o.keyframe_insert("scale", frame=F(tt))
        else:
            o.scale = (0,) * 3; o.keyframe_insert("scale", frame=F(t))

    def head_world(self, place, pos):
        z = (1.535 - self.drop - (0.38 if self.kneeling else 0)) * self.scale
        return Vector(pos) + Vector((0, 0, z))

# ------------------------------------------------------------------ props (cards). In a mitten, or free-standing facing the lens.
PROPS = os.path.join(TEA, "props")
PROP_OBJS = []
class Prop:
    def __init__(self, name, file, inst=None, hand="R", y=-0.008, scale=1.0, offset=(0.0, 0.0)):
        self.name = name; self.inst = inst; self.hand = hand
        if inst:
            arm = inst.R["armR" if hand == "R" else "armL"]; hx, hz = inst.rig["hand"]
            self.holder = empty(name + "_grip", arm, ((hx if hand == "R" else -hx) + offset[0], y, hz + offset[1]))
            if arm.type == "ARMATURE":   # v7: the hand is on the forearm, so a prop follows the elbow. A pivot empty rides
                # the forearm bone but starts exactly on the arm object, so the holder keeps arm-space coordinates
                # (shots that nudge holder.location still mean what they meant for the straight arm)
                key_ = "fopiv" + hand
                if key_ not in inst.R:
                    pv = empty(inst.name + "_" + key_, arm); pv.parent_type = "BONE"; pv.parent_bone = "fo"
                    bpy.context.view_layer.update(); pv.matrix_world = arm.matrix_world.copy()
                    inst.R[key_] = pv
                self.holder.parent = inst.R[key_]
        else:
            self.holder = empty(name + "_free")
            lt = self.holder.constraints.new("LOCKED_TRACK"); lt.target = cam; lt.track_axis = "TRACK_NEGATIVE_Y"; lt.lock_axis = "LOCK_Z"
        self.obj = card(PROPS, file, self.holder, (0, 0), 0.0, objname=name)
        self.obj.scale = (scale,) * 3
        PROP_OBJS.append(self.obj)
        self.show(-1.0, False)
        self.obj.color = (1, 1, 1, 1)

    def show(self, t, on):
        self.obj.hide_render = not on; self.obj.keyframe_insert("hide_render", frame=F(t))

    def angle(self, t, a):
        self.obj.rotation_euler.y = a; self.obj.keyframe_insert("rotation_euler", index=1, frame=F(t))

    def at(self, t, pos):
        self.holder.location = pos; self.holder.keyframe_insert("location", frame=F(t))

    def tint(self, t, rgb):
        self.obj.color = (*rgb, 1); self.obj.keyframe_insert("color", frame=F(t))

# ------------------------------------------------------------------ the cast
sen = Inst("sen", "sen", 1.0, 0.0)
sam = Inst("samurai", "samurai", 1.15, 1.3)
mas = Inst("master", "master", 0.86, 2.1)
lord = Inst("lord", "lord", 1.0, 0.7)
EXTRAS = [Inst("tA1", "townA", 0.97, 0.4), Inst("tB1", "townB", 1.0, 1.9), Inst("tC1", "townC", 0.93, 2.7),
          Inst("tA2", "townA", 1.02, 3.3), Inst("tB2", "townB", 0.96, 0.9), Inst("tC2", "townC", 0.95, 1.5),
          Inst("r1", "ronin", 1.04, 2.2), Inst("r2", "ronin", 1.0, 0.2), Inst("r3", "ronin", 1.06, 1.1)]
tA1, tB1, tC1, tA2, tB2, tC2, r1, r2, r3 = EXTRAS

bowl_sen = Prop("bowl_sen", "bowl", sen, "R", scale=1.3)
whisk = Prop("whisk_sen", "whisk", sen, "R", scale=1.2)
bowl_L = Prop("bowl_senL", "bowl", sen, "L", scale=1.3)
kettle = Prop("kettle_sen", "kettle", sen, "R", scale=0.8, offset=(0.0, -0.06))
ksen = Prop("katana_sen", "katana_sen", sen, "R")
kred = Prop("katana_red", "katana_red", sam, "R")
bowl_sam = Prop("bowl_sam", "bowl", sam, "L", scale=1.2)
klord = Prop("katana_lord", "katana_sen", lord, "L")
bowl_mas = Prop("bowl_mas", "bowl", mas, "L", scale=1.3)
stick = Prop("stick_mas", "stick", mas, "R")
khilt = Prop("katana_hilt", "katana_sen", mas, "L")
bundle = Prop("bundle_sen", "bundle", sen, "L", scale=1.2)
kron = Prop("katana_ronin", "katana_ronin", r1, "R")
stain = Prop("stain", "stain", sam, "R")                                    # re-parented to the body below
stain.holder.parent = sam.R["bob"]; stain.holder.location = (0.02, -0.012, 1.14)
floor_sword = Prop("floor_sword", "katana_sen")
scroll = Prop("scroll", "scroll")
kettle_room = Prop("kettle_room", "kettle")
leaf = Prop("leaf", "maple", scale=1.4)
khero = Prop("katana_hero", "katana_hero", scale=0.5)        # v7: drawn at 2x for close-ups
leaf2 = Prop("leaf_hero", "leaf_hero")                        # re-parented onto the blade in shot 19
stomp = Prop("stomp", "stomp")
splash = Prop("splash", "splash")
steam_sam = [Prop("steam_samR", "steam", sam, "R"), Prop("steam_samL", "steam", sam, "R")]
for pr, x in zip(steam_sam, (0.24, -0.24)):                                   # behind the head, in front of the body
    pr.holder.parent = sam.R["bob"]; pr.holder.location = (x, -0.0035, 1.30); pr.obj.scale = (0.7,) * 3
steam_kettle = Prop("steam_kettle", "steam", scale=0.9)
bubble = Prop("bubble", "bubble", scale=1.0)
bub_head = card(os.path.join(TEA, "lord"), "head", bubble.holder, (0.0, -0.06), -0.01, objname="bubble_lordhead")
bub_face = card(os.path.join(TEA, "lord"), "face_happy", bubble.holder, (0.0, -0.06), -0.012, objname="bubble_lordface")
for o in (bub_head, bub_face):
    o.scale = (0.55,) * 3; o.location.z = -(1.70 - 1.32) * 0.55
    o.hide_render = True; o.keyframe_insert("hide_render", frame=F(-1))
    PROP_OBJS.append(o)

# ------------------------------------------------------------------ effects
def tea_splash(t0, p0, p1, n=22, dur=0.5, seed=3):
    """Tea leaves the bowl in an arc toward p1: amber droplets, staggered, fading as they land."""
    rnd = random.Random(seed); m = fx._mat("FX_tea", emit=1.2, rough=0.1); objs = []
    p0, p1 = Vector(p0), Vector(p1)
    for i in range(n):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=rnd.uniform(0.025, 0.06)); o = bpy.context.object
        o.name = "FX_tea"; o.data.materials.append(m); o.visible_shadow = False; bpy.ops.object.shade_smooth()
        ts = t0 + rnd.uniform(0, 0.16); d = dur * rnd.uniform(0.8, 1.15)
        off = Vector((rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), rnd.uniform(-0.1, 0.15)))
        arc = rnd.uniform(0.25, 0.45)
        o.color = (0.30, 0.55, 0.10, 0.0); o.keyframe_insert("color", frame=F(ts - 0.02))
        for k in range(7):
            u = k / 6; p = p0.lerp(p1 + off, u) + Vector((0, 0, arc * 4 * u * (1 - u)))
            o.location = p; o.keyframe_insert("location", frame=F(ts + u * d))
            o.scale = (1 + 0.8 * math.sin(math.pi * u), 1.0, 1.0); o.keyframe_insert("scale", frame=F(ts + u * d))
            o.color = (0.30, 0.55, 0.10, 0.9 if u < 0.95 else 0.0); o.keyframe_insert("color", frame=F(ts + u * d))
        objs.append(o)
    return objs

def steam(pr, t0, t1, phase=0.0):
    """Cartoon steam wisps: rise, sway and breathe (keyed every 0.2 s)."""
    t = t0; k = 0
    while t <= t1:
        pr.obj.location.z = 0.03 * math.sin(7 * t + phase); pr.obj.keyframe_insert("location", index=2, frame=F(t))
        pr.obj.rotation_euler.y = 0.10 * math.sin(4 * t + phase); pr.obj.keyframe_insert("rotation_euler", index=1, frame=F(t))
        sz = 0.9 + 0.15 * math.sin(5 * t + phase)
        base = pr.obj.scale.x
        pr.obj.scale = (base, base, base * sz); pr.obj.keyframe_insert("scale", frame=F(t))
        t += 0.2; k += 1

steam(steam_kettle, 27.0, 51.0, 0.6)

def splash_card(t0, at, size=1.35, t_end=None, shot_t0=None):
    splash.at(t0 - 0.05, at); splash.show(shot_t0 if shot_t0 is not None else t0 - 0.05, False); splash.show(t0, True)
    for t, sz in ((t0, 0.18), (t0 + 0.12, 0.7), (t0 + 0.26, 1.0), (t0 + 0.45, 1.06)):
        splash.obj.scale = (sz * size,) * 3; splash.obj.keyframe_insert("scale", frame=F(t))
    splash.show(t_end or (t0 + 0.5), False)

# ================================================================== shots (storyboard_draft.md)
SHOTS = []; CAMK = []; LENSK = []
TINT = {"street": (1.0, 1.0, 1.0), "bridge": (1.0, 0.96, 0.90), "tearoom": (1.0, 0.86, 0.70), "hall": (1.0, 0.86, 0.66),
        "moon": (0.58, 0.68, 1.0), "silhouette": (0.09, 0.07, 0.13)}

class Shot:
    def __init__(self, n, t0, t1, place, still, hero, line):
        self.n, self.t0, self.t1, self.place, self.still, self.hero, self.line = n, t0, t1, place, still, hero, line
        self.cast = {}; self.local = {}; self.props = []; self.tint = TINT[place]
        finish_last()
        SHOTS.append(self)

    def put(self, inst, x, y, z=None, face=None, pose="stand", kneel=False, tint=None):
        if z is None:
            z = deck_z(x) if self.place == "bridge" else 0.0
        pos = W(self.place, (x, y, z))
        inst.put(self.t0, pos); inst.set_kneel(self.t0, kneel); inst.set_pose(self.t0, pose)
        inst.set_face(self.t0, face or inst.cur_face); inst.set_tint(self.t0, tint or self.tint)
        hz = 1.535 - inst.drop - (0.38 if kneel else 0)
        self.cast[inst.name] = (inst, pos, hz)
        self.local[inst.name] = (x, y, z + hz * inst.scale)
        return pos

    def head(self, *insts, dz=0.0):
        """Place-frame point between the heads of these characters (the camera centres on it)."""
        v = [self.local[i.name] for i in insts]
        return tuple(sum(c[k] for c in v) / len(v) + (dz if k == 2 else 0) for k in range(3))

    def ring(self, *keys, head_at=0.40):
        """v4 camera keys round a subject point c, in the approved style (big push-ins, orbits, crane-outs):
        (t, c, d, yaw, h, lens): d = horizontal distance, yaw in degrees (0 = from -y, + swings toward +x),
        h = height above c. The look point is lowered so c sits `head_at` down the frame (centred across it)."""
        out = []
        for t, c, d, yaw, h, lens in keys:
            c = Vector(c); yr = math.radians(yaw)
            pos = (c.x + math.sin(yr) * d, c.y - math.cos(yr) * d, c.z + h)
            dz = d * (0.5 - head_at) * 2 * 18.0 / lens
            out.append((t, pos, (c.x, c.y, c.z - dz), lens))
        return out

    def cam(self, *keys):
        """keys: (t, pos, look, lens) in this place's frame."""
        for i, (t, p, g, lens) in enumerate(keys):
            CAMK.append((t, W(self.place, p), W(self.place, g), lens, i == len(keys) - 1))

    def focus_on(self, inst=None, point=None):
        if inst is not None:
            p = self.cast[inst.name][1] + Vector((0, 0, self.cast[inst.name][2] * inst.scale))
        else:
            p = W(self.place, point)
        focus.location = p; focus.keyframe_insert("location", frame=F(self.t0))
        self.focus_pt = p

    def prop(self, pr, angle=None, at=None, tint=None):
        pr.show(self.t0, True); self.props.append(pr)
        if angle is not None:
            pr.angle(self.t0, angle)
        if at is not None:
            pr.at(self.t0, W(self.place, at))
        pr.tint(self.t0, tint or self.tint)

def finish_last():
    """Hold every pose of the previous shot until its last frame (so nothing drifts toward the next shot's pose)."""
    if SHOTS:
        prev = SHOTS[-1]
        for inst, pos, hz in prev.cast.values():
            hold(inst, prev.t1 - 1.0 / FPS)

def close_shots():
    finish_last()
    if QUAD:   # v6: each place gets its own sky, switched on the cut
        quadlook.set_place(QW, QSEL, SHOTS[0].place, F(-1.0))
        for s in SHOTS:
            quadlook.set_place(QW, QSEL, s.place, F(s.t0))
    """Hide everyone/everything not used in each shot, hold poses to the shot end."""
    allp = {p.name: p for p in (bowl_sen, whisk, bowl_L, kettle, ksen, kred, bowl_sam, klord, bowl_mas, stick, khilt, bundle, kron, stain,
                                floor_sword, scroll, kettle_room, leaf, khero, leaf2, stomp, bubble, splash, steam_kettle, *steam_sam)}
    for s in SHOTS:
        for inst in INST.values():
            if inst.name not in s.cast:
                inst.away(s.t0)
        used = {p.name for p in s.props}
        for nm, p in allp.items():
            if nm not in used:
                p.show(s.t0, False)
        on = "bubble" in used
        for o in (bub_head, bub_face):
            o.hide_render = not on; o.keyframe_insert("hide_render", frame=F(s.t0))

def hold(inst, t):
    """Re-key the current pose at t (so a later change eases from here, not from the shot start)."""
    a_l, a_r = inst.arm; R = inst.R; f = F(t)
    inst.elog.append(("hold", t))
    for o, path, idx in ((R["armL"], "rotation_euler", 1), (R["armR"], "rotation_euler", 1), (R["head_ctrl"], "rotation_euler", 1),
                         (R["head_ctrl"], "location", 2), (R["bob"], "rotation_euler", 1)):
        o.keyframe_insert(path, index=idx, frame=f)

TAKES = {"shock", "gasp", "furious", "scared", "shaken", "pale", "happy", "relieved", "cheer"}
def change(inst, t, pose=None, face=None, ease=0.14, take=None, **kw):
    """v5 (animation rules as numbers): hold -> anticipation (20 % the other way, ~5 f before) -> arrive 8 % past the
    target on the beat -> settle over ~8 f. The head follows 2 f late. A face change to a big emotion is a take:
    the whole card squashes, stretches and settles. Old behaviour with --life 0."""
    if pose and not LIFE:
        hold(inst, t - ease); inst.set_pose(t, pose, **kw)
    elif pose:
        s0 = SHOTS[-1].t0 if SHOTS else 0.0
        lead = max(0.10, min(0.30, t - s0 - 1.0 / FPS))
        a_l, a_r, tilt, lean, drop = POSES[pose]
        tgt = (kw.get("al", a_l) if kw.get("al") is not None else a_l, kw.get("ar", a_r) if kw.get("ar") is not None else a_r, tilt, lean, drop)
        old = inst.pv; d = [b - a for a, b in zip(old, tgt)]
        hold(inst, t - lead)
        if max(abs(d[0]), abs(d[1]), abs(d[3]) * 4) > 0.15 and lead >= 0.2:
            inst.key_vals(t - 0.16, [a - 0.20 * x for a, x in zip(old, d)])
        inst.key_vals(t, [g + 0.08 * x for g, x in zip(tgt, d)])
        inst.key_vals(t + 0.27, tgt)
        inst.elog.append(("chg", t, pose, lead, d[0], d[1]))
        inst.arm = tgt[:2]; inst.drop = tgt[4]; inst.pv = tgt
    if face:
        inst.set_face(t, face)
        if LIFE and (take if take is not None else face in TAKES):
            inst.take(t)

def shake(obj, path, idx, t0, t1, amp, rate=1 / 15, base=None):
    base = getattr(obj, path)[idx] if base is None else base; t = t0; k = 0
    while t < t1:
        getattr(obj, path)[idx] = base + (amp if k % 2 else -amp) * random.uniform(0.6, 1.0)
        obj.keyframe_insert(path, index=idx, frame=F(t)); t += rate; k += 1
    getattr(obj, path)[idx] = base; obj.keyframe_insert(path, index=idx, frame=F(t1))

def sword_up(arm_angle, lean=0.0):
    """Local prop angle that makes a blade drawn pointing up stand at world angle `lean` (+ = toward screen right)."""
    return lean - arm_angle

# ---------------------------------------------------------------- 01 (0.0-2.0) the spill
s = Shot("01", 0.0, 2.0, "street", 0.68, "sen", "He just spilled his hot tea")
s.put(sen, -0.70, 4.0, face="shock", pose="splashR"); s.put(sam, 0.70, 4.3, face="cold", pose="cold")
s.put(tA1, -2.2, 8.2, face="gasp", pose="raise"); s.put(tB1, 2.4, 9.0, face="gasp", pose="stand"); s.put(tC1, -0.3, 10.8, face="gasp", pose="raise")
s.put(tA2, 3.0, 12.5, face="neutral"); s.put(tC2, -3.2, 13.5, face="gasp")
s.prop(bowl_sen, angle=1.35 + 0.9)
change(sen, 0.35, pose="splashR"); sen.pop("lines", 0.42, True); sen.pop("lines", 1.6, False)
tea_splash(0.42, W("street", (-0.70 + 0.53, 4.0 - 0.05, 1.30)), W("street", (0.70, 4.2, 1.35)))
s.prop(stain, tint=(0.8, 0.8, 0.8)); stain.show(0.0, False); stain.show(0.95, True)
s.prop(splash); splash_card(0.42, W("street", (-0.70 + 0.50, 3.95, 1.22)), 1.35, 0.95, s.t0)
for k, pr in enumerate(steam_sam):
    s.prop(pr); pr.show(0.0, False); pr.show(0.95, True); steam(pr, 0.9, 4.1, k * 1.7)
c = s.head(sen, sam)
if QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam(*s.ring((0.0, c, 6.4, -14, 0.2, 24), (0.85, c, 3.6, -3, -0.25, 27), (1.99, c, 3.4, 2, -0.2, 27.5)))
else:
    s.cam(*s.ring((0.0, c, 5.6, -10, -0.7, 25), (1.15, c, 3.6, -3, -0.3, 27), (1.99, c, 3.2, 4, -0.2, 28)))
s.focus_on(sen)
if LIFE:   # v5 acting beats, each landing 2-4 f before its stressed word: the stain lands (take), "tea" -> Sen's hands fly up
    change(sam, 0.95, face="shock"); change(sen, 1.12, pose="handsup", face="nervous")
    change(sam, 1.55, face="furious", take=False)

# ---------------------------------------------------------------- 02 (2.0-4.1) the deadliest samurai
s = Shot("02", 2.0, 4.1, "street", 3.0, "samurai", "on the deadliest samurai in Japan")
s.put(sam, 0.70, 4.3, face="furious", pose="cold"); s.put(tA1, 1.9, 7.6, face="gasp", pose="raise"); s.put(tC1, -0.4, 8.4, face="gasp", pose="raise")
s.put(tB1, 3.0, 9.6, face="gasp")
s.prop(stain, tint=(0.8, 0.8, 0.8))
for pr in steam_sam:
    s.prop(pr)
sam.pop("sweat", 2.0, False)
c = s.head(sam)
if LIFE:   # v5 out-and-back reveal (Mr. Quad camera rule 4): crane off him on "deadliest samurai" to show the street
    # and the gasping crowd, hold the wide a beat, then come straight back in to him on "Japan"
    if QUAD:   # huge crane-out over the whole street on "deadliest samurai", hold, straight back in on "Japan"
        s.cam(*s.ring((2.0, c, 1.9, 18, -0.3, 30), (2.55, c, 12.5, 8, 5.5, 22), (3.1, c, 13.2, 4, 5.8, 22), (3.8, c, 1.55, -3, -0.25, 32),
                      (4.09, c, 1.45, -4, -0.25, 33)))
    else:
        s.cam(*s.ring((2.0, c, 1.9, 18, -0.3, 30), (2.62, c, 6.2, 6, 1.5, 25), (3.0, c, 6.5, 2, 1.6, 25), (4.09, c, 1.35, -4, -0.25, 32)))
    change(sam, 3.20, pose="pointL")
else:
    s.cam(*s.ring((2.0, c, 2.4, 24, -0.4, 28), (2.6, c, 1.55, 10, -0.3, 30), (4.09, c, 1.25, 0, -0.25, 32)))
s.focus_on(sam)

# ---------------------------------------------------------------- 03 (4.1-7.6) never picked a sword
s = Shot("03", 4.1, 7.6, "street", 5.6, "sen", "never picked a sword in his entire life!")
s.put(sen, -0.95, 4.0, face="nervous", pose="handsup"); s.put(tB1, -2.6, 9.0, face="neutral"); s.put(tA2, 1.6, 10.5, face="gasp")
sen.pop("sweat", 4.3, True); sen.pop("sweat", 7.5, False)
c = s.head(sen)
if QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam(*s.ring((4.1, c, 2.5, -62, -0.1, 26), (4.6, c, 1.7, -8, -0.1, 28), (6.25, c, 1.6, 0, -0.05, 29), (6.7, c, 1.2, 4, -0.05, 32),
                  (7.59, c, 1.15, 6, -0.05, 32.5)))       # whip lands, then a snap push into his face on "entire life!"
else:
    s.cam(*s.ring((4.1, c, 2.1, -48, -0.1, 26), (4.5, c, 1.8, -12, -0.1, 27), (6.2, c, 1.55, 4, -0.05, 28), (7.59, c, 1.25, 12, 0.0, 30)))
s.focus_on(sen)
if LIFE:   # "sword" -> a big shrug; "life!" -> hands up again
    change(sen, 5.38, pose="shrug", face="scared"); change(sen, 6.52, pose="handsup", face="nervous")

# ---------------------------------------------------------------- 04 (7.6-9.0) he's a tea master (insert)
s = Shot("04", 7.6, 9.0, "street", 8.3, "sen", "He's a tea master")
s.put(sen, -3.0, 9.1, face="calm", pose="hold")
s.prop(bowl_L, angle=0.30); s.prop(whisk, angle=-0.30)
whisk.holder.location.z += 0.10; whisk.holder.location.x -= 0.0
shake(sen.R["armR"], "rotation_euler", 1, 7.6, 9.0, 0.05, rate=1 / 10, base=0.30)
c = (-2.98, 9.1, 0.92)
if QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam(*s.ring((7.6, c, 2.4, -24, 0.6, 26), (8.2, c, 1.05, 4, 0.3, 34), (8.99, c, 1.0, 6, 0.3, 35), head_at=0.5))
else:
    s.cam(*s.ring((7.6, c, 1.6, -18, 0.4, 30), (8.99, c, 1.05, 6, 0.3, 34), head_at=0.5))
s.focus_on(point=(-3.0, 9.1, 0.9))

# ---------------------------------------------------------------- 05 (9.0-11.9) a gift from his lord
s = Shot("05", 9.0, 11.9, "hall", 10.4, "lord", "those swords are a gift from his lord")
s.put(lord, 0.7, 3.9, z=0.34, face="happy", pose="offerL"); s.put(sen, -0.6, 3.0, face="happy", pose="bow")
s.prop(klord, angle=-math.pi / 2 - 1.0)
c = s.head(sen, lord)
if QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam(*s.ring((9.0, c, 3.6, -24, 0.4, 20), (9.7, c, 3.0, -8, -0.15, 26), (11.89, c, 2.85, 4, -0.15, 26.5)))
else:
    s.cam(*s.ring((9.0, c, 2.3, -26, -0.6, 26), (10.4, c, 2.6, -6, -0.1, 26), (11.89, c, 3.3, 16, 0.45, 25)))
s.focus_on(lord)
if LIFE:   # "gift" -> Sen bows low
    change(sen, 10.20, pose="bowlow")

# ---------------------------------------------------------------- 06 (11.9-13.5) but the samurai doesn't know
s = Shot("06", 11.9, 13.5, "street", 12.7, "samurai", "But the samurai doesn't know that")
s.put(sen, -0.62, 2.6, face="nervous", pose="stand"); s.put(sam, 0.75, 5.2, face="smug", pose="cold")
s.put(tB1, 2.6, 9.0, face="neutral"); s.put(tC2, -1.8, 9.8, face="neutral")
s.prop(stain, tint=(0.8, 0.8, 0.8))
c = s.head(sam)
if QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam(*s.ring((11.9, c, 8.0, -30, 1.4, 22), (12.55, c, 3.0, -14, -0.35, 32), (13.49, c, 2.8, -11, -0.35, 33)))
else:
    s.cam(*s.ring((11.9, c, 4.3, -26, -0.45, 29), (13.49, c, 3.3, -14, -0.4, 32)))
s.focus_on(sam)
if LIFE:   # "know" -> a smug little shrug
    change(sam, 12.66, pose="shrug")

# ---------------------------------------------------------------- 07a (13.5-15.6) challenges him to a duel
s = Shot("07a", 13.5, 15.6, "street", 14.3, "samurai", "so he challenges him to a duel")
if LIFE:   # v5: he starts smug and arrives at the point on "challenges"; Sen's hands fly up on "him"
    s.put(sam, 0.70, 4.6, face="smug", pose="cold"); s.put(sen, -0.85, 4.1, face="nervous", pose="stand")
    change(sam, 13.84, pose="pointL", face="furious"); change(sen, 14.30, pose="raise", face="scared")
else:
    s.put(sam, 0.70, 4.6, face="furious", pose="pointL"); s.put(sen, -0.85, 4.1, face="scared", pose="raise")
s.put(tA1, -2.4, 9.0, face="gasp", pose="raise"); s.put(tC1, 2.4, 9.6, face="gasp")
s.prop(stain, tint=(0.8, 0.8, 0.8))
sen.pop("sweat", 13.6, True); sen.pop("sweat", 15.5, False)
c = s.head(sam, sen)
if QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam(*s.ring((13.5, c, 4.8, 16, -0.3, 24), (14.05, c, 3.3, -2, -0.25, 28), (14.8, c, 3.15, -5, -0.2, 28.5)), (15.59, (0.3, 3.0, 6.5), (0.0, 14.0, 6.0), 25))
else:
    s.cam(*s.ring((13.5, c, 3.9, 12, -0.35, 26), (14.7, c, 3.0, -6, -0.2, 27)), (15.59, (0.3, 3.0, 6.5), (0.0, 14.0, 6.0), 25))
s.focus_on(sam)

# ---------------------------------------------------------------- 07b (15.6-18.0) ... at sunrise on this bridge (swoop lands)
s = Shot("07b", 15.6, 18.0, "bridge", 16.80, "samurai", "at sunrise on this bridge")
if LIFE and QUAD:   # v7 (reference 14 s): the swoop lands on the two of them, he stomps on "bridge", everything jumps
    s.put(sam, 0.62, 0.95, face="furious", pose="cold"); s.put(sen, -0.62, 0.85, face="nervous", pose="stand")
    T_ST = 16.72
    for tt, z in ((T_ST - 0.30, 0.0), (T_ST - 0.10, 0.07), (T_ST, -0.035), (T_ST + 0.12, 0.0)):        # wind up, slam, recover
        sam.R["lift"].location.z = z; sam.R["lift"].keyframe_insert("location", index=2, frame=F(tt))
    sam.take(T_ST, 0.8)
    change(sen, T_ST + 0.04, pose="handsup", face="shock")                                          # the take squashes, then...
    for tt, z in ((T_ST + 0.02, 0.0), (T_ST + 0.09, 0.15), (T_ST + 0.17, 0.18), (T_ST + 0.27, 0.0)):  # ...he hops off the deck
        sen.R["lift"].location.z = z; sen.R["lift"].keyframe_insert("location", index=2, frame=F(tt))
    for tt, sz in ((T_ST + 0.27, 0.90), (T_ST + 0.36, 1.03), (T_ST + 0.46, 1.0)):                    # lands with a squash
        sen.R["bob"].scale = (1 / math.sqrt(sz), 1.0, sz); sen.R["bob"].keyframe_insert("scale", frame=F(tt))
    shake(sen.R["lift"], "location", 0, T_ST + 0.40, 17.98, 0.010, rate=1 / 20, base=0.0)           # and keeps shaking
    shake(sen.R["armL"], "rotation_euler", 1, T_ST + 0.40, 17.98, 0.05, rate=1 / 17, base=POSES["handsup"][0])
    shake(sen.R["armR"], "rotation_euler", 1, T_ST + 0.40, 17.98, 0.05, rate=1 / 19, base=POSES["handsup"][1])
    sen.pop("sweat", T_ST + 0.30, True); sen.pop("sweat", 17.98, False)
    s.prop(stomp, at=(0.86, 0.80, deck_z(0.86)))
    for tt, k in ((T_ST - 0.01, 0.0), (T_ST + 0.04, 1.2), (T_ST + 0.14, 1.5), (T_ST + 0.45, 1.6), (T_ST + 0.62, 0.0)):
        stomp.obj.scale = (k,) * 3; stomp.obj.keyframe_insert("scale", frame=F(tt))
    cam_jolt(T_ST, 0.11)
    c = s.head(sam, sen)
    s.cam((15.6, (6.5, -27.0, 12.5), (0.0, 0.0, 2.5), 25), *s.ring((16.40, c, 2.15, -8, 0.0, 21), (17.99, c, 1.95, -4, 0.0, 22)))
    s.focus_on(sam)
elif QUAD:   # v6 camera: Rick-size zooms that land on the beat and settle into a slow drift (move, land, hold)
    s.cam((15.6, (6.5, -27.0, 12.5), (0.0, 0.0, 2.5), 25), (16.9, (2.4, -14.8, 3.9), (0.0, 0.0, 2.8), 25), (17.99, (1.8, -12.8, 3.4), (0.0, 0.0, 2.9), 26))
else:
    s.cam((15.6, (6.5, -27.0, 12.5), (0.0, 0.0, 2.5), 25), (17.99, (1.8, -12.5, 3.3), (0.0, 0.0, 2.9), 25))
if not (LIFE and QUAD):
    s.focus_on(point=(0, 0, 2.6))

# ---------------------------------------------------------------- 08 (18.0-21.1) killed thirty men
s = Shot("08", 18.0, 21.1, "bridge", 19.5, "samurai", "killed thirty men the same way")
s.put(sam, 2.6, 0.05, face="cold", pose="cold")
for inst, x, y in ((r1, -0.5, -0.62), (r2, -1.5, 0.55), (r3, -2.6, -0.45)):
    s.put(inst, x, y, face="cold", pose="swordR", tint=TINT["silhouette"])
c = s.head(sam)
s.cam(*s.ring((18.0, c, 8.2, -82, 0.15, 28), (21.09, c, 5.4, -97, -0.15, 30)))
s.focus_on(sam)

# ---------------------------------------------------------------- 09 (21.1-24.6) until their swords start to shake
s = Shot("09", 21.1, 24.6, "bridge", 22.3, "r1", "standing still until their swords start to shake")
s.put(r1, -1.0, 0.6, face="nervous", pose="swordR"); s.put(sam, 1.4, 0.75, face="cold", pose="cold")
r1.pop("sweat", 21.1, True); r1.pop("sweat", 24.5, False)
s.prop(kron, angle=sword_up(-0.90, 0.12))
shake(kron.obj, "rotation_euler", 1, 21.2, 23.4, 0.035, base=sword_up(-0.90, 0.12))
c1 = s.head(r1); c2 = s.head(sam)
s.cam(*s.ring((21.1, c1, 2.0, -26, -0.1, 28), (23.35, c1, 1.4, -8, -0.05, 30), (23.5, c2, 1.75, 18, -0.2, 32), (24.59, c2, 1.5, 8, -0.2, 33)))
s.focus_on(point=(-0.6, 0.58, 3.9))

# ---------------------------------------------------------------- 10 (24.6-27.4) can't run without shaming his lord
s = Shot("10", 24.6, 27.4, "street", 26.0, "sen", "can't run without shaming his lord")
s.put(sen, 0.4, 21.3, face="scared", pose="sneak")
s.prop(bundle, angle=0.45)
change(sen, 25.6, pose="stand", face="pale")
s.prop(bubble, at=(1.05, 21.2, 2.55))
c = (0.65, 21.3, 1.95)
s.cam(*s.ring((24.6, c, 3.3, -42, -0.35, 26), (25.6, c, 2.6, -22, -0.25, 27), (27.39, c, 2.15, -8, -0.2, 28), head_at=0.42))
s.focus_on(sen)

# ---------------------------------------------------------------- 11 (27.4-31.6) begs an old swordmaster
s = Shot("11", 27.4, 31.6, "tearoom", 29.4, "master", "that night he begs an old swordmaster for one lesson")
s.put(mas, 0.62, 3.3, face="calm", pose="stand", kneel=True); s.put(sen, -0.52, 2.75, face="scared", pose="bowlow", kneel=True)
s.prop(scroll, at=(2.25, 5.25, 2.15)); s.prop(kettle_room, at=(1.7, 3.9, 0.06))
s.prop(steam_kettle, at=(1.7, 3.9, 0.32))
c = s.head(sen, mas)
s.cam(*s.ring((27.4, c, 2.9, 0, 0.9, 25), (29.0, c, 2.3, -12, 0.25, 26), (31.59, c, 1.9, -22, 0.05, 27)))
s.focus_on(mas)

# ---------------------------------------------------------------- 12 (31.6-36.2) make me some tea
s = Shot("12", 31.6, 36.2, "tearoom", 34.0, "master", "the old man ignores the sword and says, Make me some tea")
s.put(mas, 0.45, 3.2, face="sly", pose="offerL", kneel=True); s.put(sen, -0.42, 2.8, face="nervous", pose="stand", kneel=True)
s.prop(bowl_mas, angle=-1.0); s.prop(scroll, at=(2.25, 5.25, 2.15)); s.prop(kettle_room, at=(1.7, 3.9, 0.06))
s.prop(floor_sword, angle=math.pi / 2, at=(0.05, 2.75, 0.04))
s.prop(steam_kettle, at=(1.7, 3.9, 0.32))
c = s.head(sen, mas)
s.cam(*s.ring((31.6, c, 3.0, 28, 0.15, 26), (33.6, c, 2.6, 6, 0.05, 26), (36.19, c, 2.3, -14, 0.0, 27)))
s.focus_on(mas)

# ---------------------------------------------------------------- 13 (36.2-40.6) the bowl rattles (insert)
s = Shot("13", 36.2, 40.6, "tearoom", 38.0, "sen", "Our guy kneels, his hands shaking so hard the bowl rattles")
s.put(sen, -0.75, 2.7, face="nervous", pose="hold", kneel=True); s.put(mas, 0.7, 3.4, face="calm", pose="stand", kneel=True)
s.prop(bowl_L, angle=0.30); s.prop(whisk, angle=-0.30)
shake(sen.R["armL"], "rotation_euler", 1, 36.2, 40.5, 0.06, rate=1 / 15, base=-0.30)
shake(sen.R["armR"], "rotation_euler", 1, 36.2, 40.5, 0.06, rate=1 / 13, base=0.30)
c = (-0.74, 2.7, 0.5)
s.cam(*s.ring((36.2, c, 1.3, -26, 0.45, 32), (38.4, c, 1.0, -6, 0.32, 34), (40.59, c, 0.85, 10, 0.26, 36), head_at=0.5))
s.focus_on(point=(-0.74, 2.7, 0.5))

# ---------------------------------------------------------------- 14 (40.6-43.7) once he starts to whisk, they go still
s = Shot("14", 40.6, 43.7, "tearoom", 42.2, "sen", "but once he starts to whisk, they go still")
s.put(sen, -0.75, 2.7, face="calm", pose="hold", kneel=True)
s.prop(bowl_L, angle=0.30); s.prop(whisk, angle=-0.30)
c = s.head(sen)
s.cam(*s.ring((40.6, c, 1.85, 16, 0.0, 28), (43.69, c, 1.2, -6, -0.05, 31)))
s.focus_on(sen)

# ---------------------------------------------------------------- 15 (43.7-46.9) hold your sword like that
s = Shot("15", 43.7, 46.9, "tearoom", 45.3, "sen", "The old man says, Hold your sword like that")
s.put(sen, -0.45, 2.7, face="neutral", pose="swordR", kneel=True); s.put(mas, 0.45, 3.0, face="sly", pose="givehilt", kneel=True)
s.prop(ksen, angle=sword_up(-0.90, 0.10)); s.prop(scroll, at=(2.25, 5.25, 2.15))
c = s.head(sen, mas)
s.cam(*s.ring((43.7, c, 2.9, -30, 0.05, 26), (45.0, c, 2.6, -10, 0.0, 26), (46.89, c, 2.4, 10, 0.0, 27)))
s.focus_on(sen)

# ---------------------------------------------------------------- 16 (46.9-50.8) whispers one more thing ... goes pale
s = Shot("16", 46.9, 50.8, "tearoom", 48.6, "sen", "then whispers one more thing, and our guy goes pale")
s.put(mas, -0.35, 2.95, face="whisper", pose="whisper", kneel=True); s.put(sen, 0.38, 2.7, face="neutral", pose="stand", kneel=True)
change(sen, 49.4, face="pale"); sen.pop("lines", 49.4, True); sen.pop("lines", 50.7, False)
c1 = s.head(sen, mas); c2 = s.head(sen)
if LIFE and QUAD:   # v7 transition (like Rick's space-window pass): over his shoulder, into the shoji, dawn breaks through it
    s.cam(*s.ring((46.9, c1, 2.5, 16, 0.0, 26), (49.3, c1, 2.05, 0, 0.0, 27), (49.65, c2, 1.35, -4, -0.02, 31), (50.25, c2, 1.25, -8, -0.02, 32)),
          (50.55, (0.50, 2.55, 1.72), (0.25, 5.2, 1.30), 28), (50.79, (0.22, 4.86, 1.28), (0.22, 5.6, 1.28), 26))
    sb = M_SHOJI.node_tree.nodes["Principled BSDF"]
    for tt, k, col in ((50.42, 1.2, "#8FA8FF"), (50.79, 14.0, "#FFD9A8"), (50.80, 1.2, "#8FA8FF")):
        sb.inputs["Emission Strength"].default_value = k; sb.inputs["Emission Strength"].keyframe_insert("default_value", frame=F(tt))
        sb.inputs["Emission Color"].default_value = (*hexc(col), 1); sb.inputs["Emission Color"].keyframe_insert("default_value", frame=F(tt))
    for fc in M_SHOJI.node_tree.animation_data.action.fcurves:
        for k_ in fc.keyframe_points:
            if abs(k_.co.x - F(50.79)) < 0.5:
                k_.interpolation = "CONSTANT"
else:
    s.cam(*s.ring((46.9, c1, 2.5, 16, 0.0, 26), (49.3, c1, 2.05, 0, 0.0, 27), (49.65, c2, 1.35, -4, -0.02, 31), (50.79, c2, 1.2, -9, -0.02, 32)))
s.focus_on(sen)

# ---------------------------------------------------------------- 17 (50.8-55.9) at sunrise, the samurai draws
s = Shot("17", 50.8, 55.9, "bridge", 52.8, "samurai", "At sunrise, the samurai draws and waits")
s.put(sen, -1.5, 0.0, face="determined", pose="stand"); s.put(sam, 1.5, 0.0, face="cold", pose="drawR")
s.prop(kred, angle=sword_up(-2.05, 0.55))
for inst, x, y in ((tA1, -11.0, -0.8), (tB1, -12.2, 0.4), (tC1, -13.4, -0.4), (tA2, 11.4, 0.5), (tB2, 12.6, -0.6), (tC2, 13.6, 0.3)):
    s.put(inst, x, y, face="gasp", pose="stand")
c1 = s.head(sen, sam); c2 = s.head(sam)
if LIFE and QUAD:   # ...and we come out of the light into the sunrise sky, which tilts down onto the duel
    s.cam((50.8, (c1[0], c1[1] - 5.6, c1[2] - 0.7), (c1[0] + 2.0, c1[1] + 25.0, c1[2] + 21.0), 22),
          *s.ring((51.6, c1, 5.3, -22, -0.45, 25), (53.6, c2, 4.4, -60, 0.35, 27), (55.89, c2, 3.8, -71, 0.3, 29)))
else:
    s.cam(*s.ring((50.8, c1, 6.6, -4, -1.25, 25), (52.0, c1, 5.2, -30, -0.4, 25), (53.6, c2, 4.4, -60, 0.35, 27), (55.89, c2, 3.8, -71, 0.3, 29)))
s.focus_on(sam)

# ---------------------------------------------------------------- 18 (55.9-59.0) our guy raises his sword
s = Shot("18", 55.9, 59.0, "bridge", 57.6, "sen", "Our guy raises his sword, and it doesn't move")
s.put(sen, -2.2, 0.6, face="determined", pose="stand")
change(sen, 56.6, pose="swordR")
s.prop(ksen, angle=sword_up(-0.90, 0.10))
c = s.head(sen)
s.cam(*s.ring((55.9, c, 2.2, 26, -0.4, 26), (56.6, c, 1.6, 10, -0.35, 28), (58.99, c, 1.35, -6, -0.3, 30)))
s.focus_on(sen)

# ---------------------------------------------------------------- 19 (59.0-62.7) a leaf lands on the blade (insert)
s = Shot("19", 59.0, 62.7, "bridge", 60.9, "sen", "A leaf lands on the blade, and it doesn't even tremble")
if LIFE:   # v7 (reference 51 s): the blade fills the frame on a diagonal; the leaf swings down and settles on the spine
    G = (-1.25, 0.60, deck_z(-1.25) + 1.00); AB = 0.95                  # guard point (place frame), blade tilt from vertical
    s.prop(khero, at=G, angle=AB)
    s.prop(leaf2); lo = leaf2.obj; lo.parent = khero.obj; LS = 1.7; lo.scale = (LS,) * 3   # lives in the blade's frame (2x units)
    Kd, Lz = 2.0, 1.10                                                   # land 0.55 m up the blade
    u = (Lz - 0.09) / 1.60; wb = 0.104 - 0.020 * u; xs = -0.060 * u * u - wb / 2
    LAND = Vector((xs - 0.036 * LS * 0.72, -0.006, Lz))
    T0, T1 = 59.0, 60.18                                                 # from the shot start to "blade"
    ca, sa = math.cos(AB), math.sin(AB)
    for fr in range(int(round(F(T0))), int(round(F(T1))) + 1):
        uu = (fr - F(T0)) / (F(T1) - F(T0)); sp = 1 - (1 - uu) ** 1.6     # fast from above, slowing to land
        dec = (1 - sp) ** 0.6; ph = 2 * math.pi * 1.2 * sp + 0.6
        wx = -0.04 * (1 - sp) + 0.085 * math.sin(ph) * dec              # sway (metres, world plane)
        wz = 0.58 * (1 - sp) + 0.025 * math.sin(ph) ** 2 * dec           # drop, a little higher at each end of a swing
        th = (math.pi / 2 - 0.55 * math.sin(ph) * dec) * (1 - sp ** 3) + AB * sp ** 3   # tilts with the swing, ends along the blade
        lx, lz = (wx * ca - wz * sa) * Kd, (wx * sa + wz * ca) * Kd
        lo.location = LAND + Vector((lx, 0, lz)); lo.keyframe_insert("location", frame=fr)
        lo.rotation_euler.y = th - AB; lo.keyframe_insert("rotation_euler", index=1, frame=fr)
    for tt, r in ((T1 + 0.13, 0.09), (T1 + 0.27, -0.035), (T1 + 0.42, 0.012), (T1 + 0.60, 0.0)):   # it rocks, then rests
        lo.rotation_euler.y = r; lo.keyframe_insert("rotation_euler", index=1, frame=F(tt))
    for fc in lo.animation_data.action.fcurves:
        for k in fc.keyframe_points:
            if k.co.x <= F(T1) + 0.5:
                k.interpolation = "LINEAR"
    # the blade is a fixed plane here (no turning to the lens), so the camera can fly right up to a known point on it
    khero.holder.constraints[0].mute = True
    def on_blade(xd, zd, th):    # drawing point (2x units) on the card -> place frame
        x, z = xd * 0.5, zd * 0.5; bx, bz = x * math.cos(AB) + z * math.sin(AB), -x * math.sin(AB) + z * math.cos(AB)
        return Vector((G[0] + bx * math.cos(th), G[1] + bx * math.sin(th), G[2] + bz))
    th = 0.0
    for _ in range(3):           # face the 60.18 camera; the landing point is the frame centre
        c = tuple(on_blade(LAND.x, LAND.z, th))
        pc = Vector(s.ring((60.18, c, 0.94, -2, -0.11, 35), head_at=0.5)[0][1]); d_ = pc - Vector(G); th = math.atan2(d_.x, -d_.y)
    khero.holder.rotation_euler = (0, 0, th + PLACES["bridge"][1]); khero.holder.keyframe_insert("rotation_euler", frame=F(59.0))
    nrm = Vector((math.sin(th), -math.cos(th), 0))                      # the blade's face, toward the lens
    PB = on_blade(0.0, 1.30, th)                                         # bright steel just past the leaf
    s.cam(*s.ring((59.0, c, 1.06, -6, -0.12, 34), (60.18, c, 0.94, -2, -0.11, 35), (62.15, c, 0.86, 2, -0.10, 36), head_at=0.5),
          (62.69, tuple(PB + nrm * 0.10), tuple(PB - nrm), 50))         # v7 transition: dive into the steel...
    s.focus_on(point=c)
else:
    s.put(sen, -2.2, 0.6, face="determined", pose="swordR")
    s.prop(ksen, angle=sword_up(-0.90, 0.10))
    blade = (-2.2 + 0.47, 0.56, deck_z(-2.2) + 1.62)
    s.prop(leaf, at=(blade[0] - 0.25, blade[1] - 0.05, blade[2] + 0.9))
    for t, dx, dz, a in ((59.0, -0.25, 0.9, 0.6), (59.6, 0.05, 0.6, -0.4), (60.2, -0.12, 0.3, 0.5), (60.8, 0.0, 0.03, 1.2), (62.7, 0.0, 0.03, 1.2)):
        leaf.at(t, W("bridge", (blade[0] + dx, blade[1] - 0.05, blade[2] + dz))); leaf.angle(t, a)
    c = blade
    s.cam(*s.ring((59.0, c, 1.15, -12, 0.0, 32), (60.8, c, 0.82, 0, 0.05, 34), (62.69, c, 0.72, 6, 0.05, 36), head_at=0.5))
    s.focus_on(point=blade)

# ---------------------------------------------------------------- 20a (62.7-66.0) the whisper was...
s = Shot("20a", 62.7, 66.0, "tearoom", 64.3, "master", "You see, the whisper was, You can't win")
s.tint = TINT["moon"]
s.put(mas, -0.35, 2.95, face="whisper", pose="whisper", kneel=True); s.put(sen, 0.38, 2.7, face="pale", pose="stand", kneel=True)
c = s.head(sen, mas)
if LIFE and QUAD:   # ...and come out of the master's white beard, pulling back to the two of them
    mx, my, mz = s.local["master"]
    s.cam((62.7, (mx + 0.02, my - 0.34, mz - 0.12), (mx, my, mz - 0.12), 30), *s.ring((63.35, c, 2.2, -14, 0.05, 27), (65.99, c, 1.9, 8, 0.0, 28)))
else:
    s.cam(*s.ring((62.7, c, 2.3, -20, 0.05, 27), (65.99, c, 1.9, 8, 0.0, 28)))
s.focus_on(mas)

# ---------------------------------------------------------------- 20b (66.0-68.8) ... cut him back
s = Shot("20b", 66.0, 68.8, "bridge", 67.6, "sen", "so when he cuts you, cut him back")
s.put(sen, -2.2, 0.6, face="determined", pose="swordR")
s.prop(ksen, angle=sword_up(-0.90, 0.10))
c = s.head(sen)
s.cam(*s.ring((66.0, c, 1.6, -22, -0.25, 30), (68.79, c, 1.1, 0, -0.2, 33)))
s.focus_on(sen)

# ---------------------------------------------------------------- 21 (68.8-71.7) a man ready to die with him
s = Shot("21", 68.8, 71.7, "bridge", 70.3, "samurai", "The samurai sees a man ready to die with him")
s.put(sam, 2.2, 0.0, face="uneasy", pose="drawR"); s.prop(kred, angle=sword_up(-2.05, 0.55))
sam.pop("sweat", 69.3, True); sam.pop("sweat", 71.6, False)
c = s.head(sam)
s.cam(*s.ring((68.8, c, 2.3, 30, -0.2, 28), (71.69, c, 1.6, 12, -0.15, 30)))
s.focus_on(sam)

# ---------------------------------------------------------------- 22 (71.7-76.8) the sword that's shaking is his
s = Shot("22", 71.7, 76.8, "bridge", 74.4, "samurai", "for the first time in thirty duels, the sword that's shaking is his")
s.put(sam, 2.2, 0.0, face="uneasy", pose="drawR"); s.prop(kred, angle=sword_up(-2.05, 0.55))
change(sam, 74.0, face="shaken"); sam.pop("sweat", 71.8, True); sam.pop("sweat", 76.7, False)
shake(kred.obj, "rotation_euler", 1, 71.8, 76.7, 0.04, base=sword_up(-2.05, 0.55))
c = s.head(sam)
s.cam(*s.ring((71.7, c, 2.4, -22, 0.3, 30), (73.9, c, 1.9, -5, 0.1, 31), (74.05, c, 1.35, 0, 0.0, 34), (75.6, c, 1.4, 4, 0.0, 35),
              (76.79, c, 1.3, 8, 0.0, 36)))
s.focus_on(sam)

# ---------------------------------------------------------------- 23 (76.8-80.9) puts it away, bows, asks for tea
s = Shot("23", 76.8, 80.9, "bridge", 79.2, "samurai", "So he puts it away, bows, and asks for a cup of tea")
s.put(sam, 0.95, 0.0, face="respect", pose="cold"); s.put(sen, -0.95, 0.0, face="shock", pose="swordR")
change(sam, 77.9, pose="bowL"); change(sen, 78.6, face="relieved")
s.prop(ksen, angle=sword_up(-0.90, 0.10))
for inst, x, y in ((tA1, -2.4, 1.15), (tB1, -3.1, 0.9), (tC1, -1.9, 1.3), (tA2, 2.5, 1.15), (tB2, 3.2, 0.85), (tC2, 2.0, 1.3)):
    s.put(inst, x, y, face="cheer", pose="cheer")
c = s.head(sen, sam)
s.cam(*s.ring((76.8, c, 3.9, -12, 0.35, 26), (78.2, c, 4.3, 0, 0.5, 25), (80.89, c, 5.8, 14, 1.2, 25)))
s.focus_on(sam)

# ---------------------------------------------------------------- 24 (80.9-84.7) so relieved his hands shake again
s = Shot("24", 80.9, 84.7, "bridge", 82.6, "sen", "And our guy is so relieved, his hands start shaking again")
s.put(sen, -1.2, 0.6, face="relieved", pose="pour"); s.put(sam, -0.15, 0.95, face="respect", pose="offerR")
s.prop(kettle, angle=1.4); s.prop(bowl_sam, angle=1.0)
sen.pop("sweat", 83.2, True)
shake(sen.R["armR"], "rotation_euler", 1, 83.2, 84.7, 0.05, base=-0.80)
c = s.head(sen, sam)
s.cam(*s.ring((80.9, c, 2.9, 26, -0.1, 26), (82.8, c, 2.6, 8, -0.05, 26), (84.69, c, 2.4, -8, -0.05, 27)))
s.focus_on(sen)

# ---------------------------------------------------------------- 25 (84.7-85.7) and for the second time,
s = Shot("25", 84.7, DUR, "bridge", 85.25, "samurai", "And for the second time,")
s.put(sen, -0.75, 0.5, face="shock", pose="splashR"); s.put(sam, 0.70, 0.8, face="furious", pose="cold")
s.prop(bowl_sen, angle=1.35 + 0.9); s.prop(stain, tint=(0.8, 0.8, 0.8))
sen.pop("lines", 84.8, True)
tea_splash(84.82, W("bridge", (-0.75 + 0.53, 0.45, deck_z(-0.75) + 1.30)), W("bridge", (0.7, 0.7, deck_z(0.7) + 1.35)), seed=9)
s.prop(splash); splash_card(84.82, W("bridge", (-0.75 + 0.50, 0.45, deck_z(-0.75) + 1.22)), 1.35, DUR, s.t0)
c = s.head(sen, sam)
s.cam(*s.ring((84.7, c, 3.9, -6, -0.3, 25), (85.3, c, 3.15, 2, -0.2, 27), (DUR - 0.01, c, 3.0, 4, -0.2, 27.5)))   # lands, holds 0.6 s past the last word
s.focus_on(sen)

close_shots()

# ------------------------------------------------------------------ camera keys: bezier inside each shot, a cut between shots
def key_cam():
    for t, p, g, lens, last in CAMK:
        cam.location = p; cam.keyframe_insert("location", frame=F(t)); tgt.location = g; tgt.keyframe_insert("location", frame=F(t))
        cam_d.lens = lens; cam_d.keyframe_insert("lens", frame=F(t))
    ends = {round(F(t), 3) for t, p, g, lens, last in CAMK if last}
    for ob, data in ((cam, False), (tgt, False), (cam_d, True)):
        for fc in ob.animation_data.action.fcurves:
            kps = fc.keyframe_points
            for i, k in enumerate(kps):
                k.handle_left_type = k.handle_right_type = "FREE"
            if LIFE:   # v5: one shared slope per key (monotone cubic, Fritsch-Carlson), so speed never jumps at a key:
                # a whip lands into the slow drift instead of losing 80 % of its speed in one frame (motion_check JERK)
                end = [round(k.co.x, 3) in ends for k in kps]
                sec = [(kps[i + 1].co.y - kps[i].co.y) / (kps[i + 1].co.x - kps[i].co.x) for i in range(len(kps) - 1)]
                for i, k in enumerate(kps):
                    first = i == 0 or end[i - 1]
                    if end[i]:
                        m = 0.78 * sec[i - 1] if i > 0 and not first else 0.0
                    elif first:
                        m = 0.78 * sec[i] if i < len(sec) else 0.0
                    else:
                        s0, s1 = sec[i - 1], sec[i]
                        m = 0.0 if s0 * s1 <= 0 else 2 * s0 * s1 / (s0 + s1)
                    if not first:
                        d = k.co.x - kps[i - 1].co.x; k.handle_left = (k.co.x - d / 3, k.co.y - m * d / 3)
                    if not end[i] and i + 1 < len(kps):
                        d = kps[i + 1].co.x - k.co.x; k.handle_right = (k.co.x + d / 3, k.co.y + m * d / 3)
                    if end[i]:
                        k.interpolation = "CONSTANT"
                fc.update()
                continue
            for i, k in enumerate(kps):
                if round(k.co.x, 3) in ends:
                    k.interpolation = "CONSTANT"
                    continue
                if i + 1 < len(kps):          # this key starts a segment inside a shot: gentle ease, never a stop
                    n = kps[i + 1]; d = n.co.x - k.co.x; dv = n.co.y - k.co.y
                    k.handle_right = (k.co.x + d / 3, k.co.y + dv * 0.26)
                    n.handle_left = (n.co.x - d / 3, n.co.y - dv * 0.26)
            fc.update()
key_cam()

# constant interpolation for everything that cuts
for inst in INST.values():
    set_interp(inst.R["root"], "CONSTANT")
    for o in inst.cards:
        set_interp(o, "CONSTANT", "hide_render"); set_interp(o, "CONSTANT", "color")
    set_interp(inst.R["lift"], "CONSTANT")
for o in PROP_OBJS:
    set_interp(o, "CONSTANT", "hide_render"); set_interp(o, "CONSTANT", "color")
set_interp(focus, "CONSTANT")
for pr in (floor_sword, scroll, kettle_room, bubble, steam_kettle):
    set_interp(pr.holder, "CONSTANT")
if LIFE and QUAD:   # v7: the stomp and the hop are motion, not cuts
    for inst_ in (sam, sen):
        for fc in inst_.R["lift"].animation_data.action.fcurves:
            for k in fc.keyframe_points:
                if F(16.3) <= k.co.x < F(17.99):
                    k.interpolation = "BEZIER"

# ------------------------------------------------------------------ coat flap: a spring that follows the body's gestures + a breeze
def fc_get(ob, path, idx):
    ad = ob.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            if fc.data_path == path and fc.array_index == idx:
                return fc
    return None

COAT_LOG = []
def animate_coats():
    for inst in INST.values():
        if "tail" not in inst.R:
            continue
        R = inst.R
        srcs = [(fc_get(R["armR"], "rotation_euler", 1), -0.30), (fc_get(R["armL"], "rotation_euler", 1), 0.30),
                (fc_get(R["bob"], "rotation_euler", 1), 3.2), (fc_get(R["head_ctrl"], "location", 2), 2.0)]
        wind_place = lambda f: 0.0
        w0 = 2 * math.pi * 1.7; zeta = 0.28; dt = 1.0 / FPS
        x = v = 0.0; prev = None; vals = []
        f_end = int(F(DUR)) + 2
        for f in range(1, f_end + 1):
            cur = [fc.evaluate(f) if fc else 0.0 for fc, _ in srcs]
            drive = 0.0
            if prev is not None:
                for (fc, g), a, b in zip(srcs, cur, prev):
                    dv = (a - b) / dt
                    if abs(dv) < 40:                          # ignore cuts between shots
                        drive += g * dv
            prev = cur
            t = (f - 1) / FPS
            breeze = 0.16 * math.sin(2 * math.pi * 0.45 * t + inst.R["root"].name.__len__()) + 0.05 * math.sin(2 * math.pi * 1.1 * t)
            target = max(-1.0, min(1.0, 0.20 * drive)) + breeze
            a = w0 * w0 * (target - x) - 2 * zeta * w0 * v
            v += a * dt; x += v * dt
            x = max(-1.0, min(1.0, x))
            vals.append((f, x, 0.35 + 0.35 * math.sin(2 * math.pi * 1.3 * t) + min(0.6, abs(v) * 0.08)))
        for rr in (inst.R, inst.T):
            keys = rr["tail"].data.shape_keys
            for nm, fn in (("swingR", lambda x, r: max(0.0, x)), ("swingL", lambda x, r: max(0.0, -x)), ("ripple", lambda x, r: r)):
                kb = keys.key_blocks[nm]; kb.value = 0.0
                kb.keyframe_insert("value", frame=1)          # makes the action + slot the Blender 4.5 way
                kad = keys.animation_data
                try:
                    from bpy_extras import anim_utils
                    fcs = anim_utils.action_get_channelbag_for_slot(kad.action, kad.action_slot).fcurves
                except Exception:
                    fcs = kad.action.fcurves
                fc = [c_ for c_ in fcs if c_.data_path == f'key_blocks["{nm}"].value'][0]
                fc.keyframe_points.clear(); fc.keyframe_points.add(len(vals))
                co = []
                for f, x, r in vals:
                    co += [f, fn(x, r)]
                fc.keyframe_points.foreach_set("co", co)
                for k in fc.keyframe_points:
                    k.interpolation = "LINEAR"
                fc.update()
        peaks = []
        for f, x, r in sorted(vals, key=lambda q: -abs(q[1])):
            if all(abs(f - g) > FPS * 1.5 for g, _ in peaks):
                peaks.append((f, x))
            if len(peaks) == 6:
                break
        COAT_LOG.append((inst.name, [(round((f - 1) / FPS, 2), round(x, 2)) for f, x in peaks]))
animate_coats()
print("coat flap:", COAT_LOG)

# ------------------------------------------------------------------ v5 faces: base faces from the shots + blinks + lip sync
# (Mr. Quad rules: blinks every 2-5 s at random, never in sync between characters, 3 frames shut; mouths change on 2s,
#  open on each syllable's middle, half open at its edges, shut between words)
WORDS = json.load(open(os.path.join(ROOT, "videos", "tea-duel", "words.json"), encoding="utf-8"))
TALK = [("samurai", 13.80, 15.60)]        # who mouths the voice-over, and when (07a: "challenges him to a duel")
def _syll(w):
    return max(1, len(re.findall(r"[aeiouy]+", w.lower().strip(".,!?\"'"))))
def key_faces():
    f0, f1 = int(F(-1.0)) - 1, int(F(DUR)) + 2
    log_n = {"blink": 0, "talk": 0}
    for inst in INST.values():
        log = sorted(enumerate(inst.face_log), key=lambda e: (e[1][0], e[0]))
        frames = list(range(f0, f1)); name = {}; k = 0; cur = log[0][1][1]
        for f in frames:
            while k < len(log) and F(log[k][1][0]) <= f + 1e-6:
                cur = log[k][1][1]; k += 1
            name[f] = cur
        talk = set()
        if LIFE:
            for who, t0, t1 in TALK:
                if inst.name != who:
                    continue
                for f in range(int(math.ceil(F(t0))), int(F(t1)) + 1):
                    tq = (f - 1 - ((f - 1) % 2)) / FPS                  # on 2s
                    w = next((w for w in WORDS if w["start"] <= tq < w["end"]), None)
                    if w is None:
                        continue
                    u = (tq - w["start"]) / max(1e-3, w["end"] - w["start"]) * _syll(w["w"])
                    shp = "ta" if (w["end"] - w["start"] < 0.12 or not 0.2 < u % 1 < 0.75) else "tb"
                    if f"{name[f]}_{shp}" in inst.faces:
                        name[f] = f"{name[f]}_{shp}"; talk.add(f); log_n["talk"] += 1
            rng = random.Random(sum(map(ord, inst.name)) * 31 + 5)
            t = rng.uniform(0.4, 2.6)
            while t < DUR:
                fb = int(round(F(t)))
                for f in range(fb, fb + 3):
                    if f in name and f not in talk and f"{name[f]}_bl" in inst.faces:
                        name[f] = f"{name[f]}_bl"
                log_n["blink"] += 1
                t += rng.uniform(2.0, 5.0)
        prev = None
        for f in frames:
            if name[f] != prev:
                for nm, o in inst.faces.items():
                    o.hide_render = nm != name[f]; o.keyframe_insert("hide_render", frame=f)
                prev = name[f]
    print("v5 faces:", log_n)
key_faces()

def key_elbows():
    """v7: elbows from the pose log. Each pose has its bend (ELBOW); a hand holding a prop in that shot keeps its arm
    straight (prop angles were set for straight arms). On a pose change the forearm drags behind the shoulder, then
    whips 18 % past and settles: the follow-through that makes arms feel bendy instead of stiff."""
    def shot_at(t):
        for sh in SHOTS:
            if sh.t0 - 1e-6 <= t < sh.t1:
                return sh
    def busy(inst, side, t):
        sh = shot_at(t)
        return bool(sh) and any(getattr(p, "inst", None) is inst and p.hand == side for p in sh.props)
    for inst in INST.values():
        cur = {"L": 0.0, "R": 0.0}
        def key(side, t, e):
            pb = inst.R["arm" + side].pose.bones["fo"]; pb.rotation_axis_angle[0] = e if side == "L" else -e
            pb.keyframe_insert("rotation_axis_angle", index=0, frame=F(t))
        pose_now = "stand"
        for ev in sorted(inst.elog, key=lambda e: e[1]):
            kind, t = ev[0], ev[1]
            if kind == "hold":
                for sd in "LR":
                    key(sd, t, cur[sd])
                continue
            pose_now = ev[2]
            for i, sd in enumerate("LR"):
                b = busy(inst, sd, t + 0.01); tgt = 0.0 if b else ELBOW.get(pose_now, (0.0, 0.0))[i]
                if kind == "set":
                    key(sd, t, tgt)
                else:
                    lead, dsh = ev[3], (ev[4] if sd == "L" else -ev[5])
                    k = 0.25 if b else 1.0
                    lag = max(-0.40, min(0.40, 0.30 * dsh)) * k; over = max(-0.20, min(0.20, 0.18 * dsh)) * k
                    key(sd, t - lead, cur[sd]); key(sd, t - 0.07, 0.5 * (cur[sd] + tgt) - lag)
                    key(sd, t + 0.06, tgt + over); key(sd, t + 0.30, tgt)
                cur[sd] = tgt
if LIFE and A.get("bend", "1") == "1":
    key_elbows()

# tea room lights per shot: lantern-warm, but moonlit blue in 20a
for t, e_and, e_room, e_moon in ((-1, 140, 90, 60), (62.7, 10, 0, 240), (66.0, 140, 90, 60)):
    al.data.energy = e_and; al.data.keyframe_insert("energy", frame=F(t))
    rw.data.energy = e_room; rw.data.keyframe_insert("energy", frame=F(t))
    mf.data.energy = e_moon; mf.data.keyframe_insert("energy", frame=F(t))
for o in (al, rw, mf):
    set_interp(o, "CONSTANT", data=True)

# ------------------------------------------------------------------ compositor: bloom + saturation + character pop (as build_scene.py)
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
_GL = (("Threshold", 2.2), ("Strength", 0.3)) if QUAD else (("Threshold", 1.1), ("Strength", 0.55))   # v6: Mr. Quad uses no bloom
for nm, v in (*_GL, ("Size", 0.7), ("Mix", -0.55), ("Quality", "HIGH")):
    try:
        setn(gl, nm, v)
    except Exception as e:
        print("glare", nm, e)
setn(hs, "Saturation", float(A.get("sat", 1.0)) if QUAD else 1.1)   # v6: refs measure S 100-133, ours was 167-208
nt.links.new(rl.outputs["Image"], gl.inputs["Image"]); nt.links.new(gl.outputs["Image"], hs.inputs["Image"])
# v4 warm grade (Gus: yellow-orange cast b* +9..+22 vs ours -10..+7); shadows lean violet, highlights golden
cb = nt.nodes.new("CompositorNodeColorBalance"); cb.correction_method = "LIFT_GAMMA_GAIN"
try:
    cb.lift = (1.0, 0.97, 1.04); cb.gamma = (1.03, 1.0, 0.94); cb.gain = (1.06, 1.0, 0.88)
    if QUAD:   # the Cycles light is already warm (b* +22); keep only the violet shadows and a touch of gold
        cb.lift = (1.0, 0.98, 1.03); cb.gamma = (1.0, 1.0, 1.0); cb.gain = (1.02, 1.0, 0.97)
except Exception as e:
    print("colorbalance", e)
nt.links.new(hs.outputs["Image"], cb.inputs["Image"]); nt.links.new(cb.outputs["Image"], co.inputs["Image"])
hs = cb                                            # the pop step below works on the graded image
if A["pop"] == "1":
    POP_K = float(A["popk"])
    sc.view_layers[0].use_pass_cryptomatte_object = True
    cm = nt.nodes.new("CompositorNodeCryptomatteV2"); cm.source = "RENDER"; cm.scene = sc
    cm.matte_id = ",".join(o.name for o in CARD_OBJS)
    bw = nt.nodes.new("CompositorNodeRGBToBW"); nt.links.new(hs.outputs["Image"], bw.inputs[0])
    fac = nt.nodes.new("CompositorNodeMath"); fac.operation = "MULTIPLY_ADD"
    nt.links.new(bw.outputs[0], fac.inputs[0]); fac.inputs[1].default_value = POP_K; fac.inputs[2].default_value = 1.0
    up = nt.nodes.new("CompositorNodeMixRGB"); up.blend_type = "MULTIPLY"; up.inputs[0].default_value = 1.0
    nt.links.new(hs.outputs["Image"], up.inputs[1]); nt.links.new(fac.outputs[0], up.inputs[2])
    sel = nt.nodes.new("CompositorNodeMixRGB"); nt.links.new(cm.outputs["Matte"], sel.inputs[0])
    nt.links.new(hs.outputs["Image"], sel.inputs[1]); nt.links.new(up.outputs[0], sel.inputs[2])
    nt.links.new(sel.outputs[0], co.inputs["Image"])
    print("POP character lift on", len(CARD_OBJS), "cards", flush=True)

# ------------------------------------------------------------------ v5 one-sun check: one shadow direction per place
def one_sun_check():
    bad = []
    for place in PLACES:
        root = bpy.data.objects.get("SET_" + place)
        local = [o.name for o in sc.objects if o.type == "LIGHT" and o.data.use_shadow and o.data.energy > 0
                 and o.data.type != "SUN" and root is not None and o.parent == root]
        if len(local) > 1:
            bad.append(f"{place}: {len(local)} shadowed lights {local}")
    suns = [o.name for o in sc.objects if o.type == "LIGHT" and o.data.type == "SUN" and o.data.use_shadow]
    if len(suns) > 1:
        bad.append(f"{len(suns)} shadowed suns {suns}")
    print("ONE-SUN", "ok" if not bad else "FAIL " + "; ".join(bad), flush=True)
one_sun_check()

# ------------------------------------------------------------------ shot list, audit, render
def strip_times(s):
    """--strip 1: the start, the storyboard still and the end of each shot, so camera moves can be judged from stills."""
    if A["strip"] != "1":
        return [s.still]
    a, b = s.t0 + 0.12, s.t1 - 0.12
    return [round(a, 2), round(min(max(s.still, a + 0.2), b - 0.2), 2), round(b, 2)]
os.makedirs(A["out"], exist_ok=True)
want = [x for x in A["shots"].split(",") if x]
todo = [s for s in SHOTS if not want or s.n in want]
with open(os.path.join(A["out"], "shots.json"), "w") as fh:
    json.dump([dict(n=s.n, t0=s.t0, t1=s.t1, place=s.place, still=s.still, hero=s.hero, line=s.line) for s in SHOTS], fh, indent=1)
if A["audit"] == "1":
    ignore = CARD_OBJS + PROP_OBJS + FALL + [o for o in sc.objects if o.name.startswith(("FX_", "SH_", "HazeBox", "RiverMist"))]
    lines = []; total = 0
    for s in todo:
        inst = INST.get(s.hero)
        if inst is None:
            lines.append(f"{s.n}: (no character)"); continue
        sc.frame_set(int(round(F(s.still))))
        hz = s.cast[inst.name][2]
        sub = os.path.join(A["out"], "audit", s.n)
        total += audit.run(sc, cam, inst.R["root"], F, strip_times(s), sub, ignore, head_z=hz, chest_z=max(0.5, hz - 0.5))
        lines.append(f"{s.n} ({s.hero}): " + open(os.path.join(sub, "audit.txt")).read().splitlines()[0])
    with open(os.path.join(A["out"], "audit.txt"), "w") as fh:
        fh.write("\n".join(lines) + f"\n{total} fault(s)\n")
    print(f"AUDIT-ALL {len(todo)} shots, {total} fault(s)", flush=True)
if A["save"]:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(A["save"]))
sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 94
if A["mode"] == "stills" and A.get("at"):          # v7: stills at exact times, e.g. --at 16.75,59.6,62.69
    for t in [float(x) for x in A["at"].split(",")]:
        sc.frame_set(int(round(F(t))))
        sc.render.filepath = os.path.join(A["out"], f"at_{t:06.2f}s.jpg")
        if 59.0 <= t < 62.7:
            print("POS leaf", tuple(round(v, 3) for v in leaf2.obj.matrix_world.translation), "tgt", tuple(round(v, 3) for v in tgt.matrix_world.translation),
                  "cam", tuple(round(v, 3) for v in cam.matrix_world.translation), flush=True)
        t0 = time.time(); bpy.ops.render.render(write_still=True)
        print(f"STILL at t={t:.2f}s took {time.time() - t0:.1f}s", flush=True)
elif A["mode"] == "check":   # v7: which already-rendered frames (in --base) a fix touches, so only those are re-rendered
    # Flags a frame when a character's two arms overlap on screen (opaque parts only) or the whisk is on screen.
    from bpy_extras.object_utils import world_to_camera_view as w2c
    import numpy as np
    frames = sorted(int(x[2:6]) for x in os.listdir(A["base"]) if x.startswith("f_") and x.endswith(".jpg"))
    pairs = [(o, bpy.data.objects[o.name.replace("armL_m", "armR_m")]) for o in bpy.data.objects
             if o.name.endswith("armL_m") and not o.name.startswith("SH_") and o.type == "MESH"]
    sat = {}
    def alpha_sat(o):                                  # summed-area table of the arm image's opaque pixels
        for nd in o.active_material.node_tree.nodes:
            if nd.type == "TEX_IMAGE" and nd.image:
                im = nd.image; key = im.name
                if key not in sat:
                    w, h = im.size; px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px)
                    a = (px.reshape(h, w, 4)[:, :, 3] > 0.5).astype(np.int32)
                    sat[key] = (np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0))), w, h)
                return sat[key]
    def opaque(st, uvs):
        s_, w, h = st; us = [u for u, v in uvs]; vs = [v for u, v in uvs]
        x0, x1 = int(max(0, min(us)) * w), int(min(1, max(us)) * w + 1); y0, y1 = int(max(0, min(vs)) * h), int(min(1, max(vs)) * h + 1)
        x1 = min(x1, w); y1 = min(y1, h)
        return x1 > x0 and y1 > y0 and (s_[y1, x1] - s_[y0, x1] - s_[y1, x0] + s_[y0, x0]) > 0
    def tris(o, dg):
        if o.hide_render: return []
        st = alpha_sat(o); oe = o.evaluated_get(dg); me = oe.to_mesh(); mw = oe.matrix_world
        pts = [w2c(sc, cam, mw @ v.co) for v in me.vertices]; me.calc_loop_triangles(); uvl = me.uv_layers.active.data
        T = [[(pts[i].x, pts[i].y) for i in lt.vertices] for lt in me.loop_triangles
             if all(pts[i].z > 0 for i in lt.vertices) and opaque(st, [tuple(uvl[l].uv) for l in lt.loops])]
        oe.to_mesh_clear(); return T
    def sep(a, b):                                     # separating-axis test for two 2D triangles
        for P in (a, b):
            for i in range(3):
                (x0, y0), (x1, y1) = P[i], P[(i + 1) % 3]; nx, ny = y0 - y1, x1 - x0
                pa = [nx * x + ny * y for x, y in a]; pb = [nx * x + ny * y for x, y in b]
                if max(pa) < min(pb) or max(pb) < min(pa): return True
        return False
    def on_screen(a, b):
        xs = [p[0] for p in a + b]; ys = [p[1] for p in a + b]
        return max(xs) > 0 and min(xs) < 1 and max(ys) > 0 and min(ys) < 1
    redo = {}
    for f in frames:
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        for L, R in pairs:
            TL, TR = tris(L, dg), tris(R, dg)
            if any(on_screen(a, b) and not sep(a, b) for a in TL for b in TR):
                redo.setdefault(f, []).append(L.name.replace("_armL_m", " arms cross"))
        if not whisk.obj.hide_render:
            c = w2c(sc, cam, whisk.obj.matrix_world.translation)
            if c.z > 0 and -0.2 < c.x < 1.2 and -0.2 < c.y < 1.2:
                redo.setdefault(f, []).append("whisk")
    with open(A["redo"], "w") as fh:
        for f in sorted(redo):
            fh.write(f"{f} {(f - 1) / FPS:.2f}s {', '.join(redo[f])}\n")
    print(f"CHECK {len(frames)} frames, {len(redo)} to re-render -> {A['redo']}", flush=True)
elif A["mode"] == "stills":
    for s in todo:
        for k, t in enumerate(strip_times(s)):
            sc.frame_set(int(round(F(t))))
            tag = "abc"[k] if A["strip"] == "1" else ""
            sc.render.filepath = os.path.join(A["out"], f"shot_{s.n}{tag}_{t:05.2f}s.jpg")
            t0 = time.time(); bpy.ops.render.render(write_still=True)
            print(f"STILL {s.n}{tag} t={t:.2f}s took {time.time() - t0:.1f}s", flush=True)
else:
    if A.get("t0"):                                   # a time range only
        sc.frame_start = int(round(F(float(A["t0"])))); sc.frame_end = int(round(F(float(A["t1"]))))
    # Motion blur samples half a frame either side, so the first frame of a shot would blend in the last pose of the
    # previous one (a ghost frame at every cut). Render frame by frame and switch blur off on the frames at each cut.
    cuts = set()
    for s in SHOTS[1:]:
        fc_ = F(s.t0); cuts |= {math.floor(fc_ - 1e-6), math.floor(fc_ - 1e-6) + 1, int(round(fc_))}
    # v5 partial re-render (Mr. Quad's bake-once rule): --shots 02,07a --base OLD  renders only those shots' frames and
    # copies every other frame from OLD, so the new folder is a whole clip and OLD is never touched.
    only = None
    if A["base"]:
        assert want, "--base needs --shots (the shots to re-render)"
        assert os.path.abspath(A["base"]) != os.path.abspath(A["out"]), "--out must be a new folder, not --base"
        mark = os.path.join(A["out"], ".partial")
        assert not [x for x in os.listdir(A["out"]) if x.startswith("f_")] or os.path.exists(mark), \
            "out folder already has frames that are not from a partial run: never overwrite"
        open(mark, "w").write(A["shots"])
        only = set()
        for s in todo:
            only |= set(range(int(math.ceil(F(s.t0) - 1e-6)), int(math.ceil(F(s.t1) - 1e-6))))
        import shutil
        n_copy = 0
        for f in range(sc.frame_start, sc.frame_end + 1):
            src_, dst_ = os.path.join(A["base"], f"f_{f:04d}.jpg"), os.path.join(A["out"], f"f_{f:04d}.jpg")
            if f not in only and os.path.exists(src_) and not os.path.exists(dst_):
                shutil.copy2(src_, dst_); n_copy += 1
        print(f"PARTIAL re-render {len(only)} frames of shots {A['shots']}, copied {n_copy} from {A['base']}", flush=True)
    t0 = time.time(); n_ = 0
    for f in range(sc.frame_start, sc.frame_end + 1):
        out_ = os.path.join(A["out"], f"f_{f:04d}.jpg")
        if only is not None and f not in only:
            continue
        if os.path.exists(out_) and os.path.getsize(out_) > 0:
            continue                                  # resumable
        sc.frame_set(f); sc.render.use_motion_blur = f not in cuts and not QUAD
        sc.render.filepath = out_; bpy.ops.render.render(write_still=True); n_ += 1
        if n_ % 50 == 0:
            el = time.time() - t0; print(f"FRAME {f}/{sc.frame_end}  {el / n_:.2f}s/frame", flush=True)
    print(f"ANIM {sc.frame_end} frames took {time.time() - t0:.1f}s", flush=True)
