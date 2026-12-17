"""Effects, all keyed in seconds so 30 and 60 fps match (kit idea: kit/fx.js).

puff()      dust or smoke: soft blobs that swell, drift up and fade (landings, stomps, steam, a car pulling off)
rings()     sound rings: bright rings that spread and fade (a shout, a bell, a phone ringing)
flame()     a flickering flame (torches, a stove, a rocket)
falling()   debris that drops with gravity, spins and settles (tiles, books, sparks, confetti)
bubbles()   bubbles that wobble upward (water, a fizzy drink, underwater)
Every effect object fades through its object colour's alpha (Object Info), so one material serves many objects.
"""
import bpy, bmesh, math, random
from mathutils import Vector

def _mat(name, emit=0.0, rough=0.6, glossy=False):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name); m.use_nodes = True; m.surface_render_method = "DITHERED"
    n = m.node_tree.nodes; l = m.node_tree.links; b = n["Principled BSDF"]
    oi = n.new("ShaderNodeObjectInfo")
    l.new(oi.outputs["Color"], b.inputs["Base Color"]); l.new(oi.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.05 if glossy else rough
    if emit:
        l.new(oi.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = emit
    if glossy:
        b.inputs["Transmission Weight"].default_value = 0.9; b.inputs["IOR"].default_value = 1.33
    return m

def _col(o, rgb, a, f):
    o.color = (*rgb, a); o.keyframe_insert("color", frame=f)

def _blob(name, r, sub=2):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=r); o = bpy.context.object; o.name = name
    bpy.ops.object.shade_smooth(); return o

def puff(F, at, t0, n=14, r=0.11, spread=0.6, rise=0.4, life=0.8, rgb=(0.62, 0.52, 0.42), seed=1):
    rnd = random.Random(seed); m = _mat("FX_puff", emit=0.1, rough=1.0); objs = []
    for i in range(n):
        a = rnd.uniform(0, 2 * math.pi); d = rnd.uniform(0.4, 1.0) * spread; s = rnd.uniform(0.6, 1.2)
        o = _blob("FX_puff", r * s); o.data.materials.append(m); o.visible_shadow = False
        p0 = Vector(at) + Vector((math.cos(a) * 0.1, math.sin(a) * 0.1, 0.05))
        p1 = Vector(at) + Vector((math.cos(a) * d, math.sin(a) * d, rise * rnd.uniform(0.5, 1.0)))
        ts = t0 + rnd.uniform(0, 0.08)
        for t, p, sc_, al in ((ts - 0.01, p0, 0.01, 0.0), (ts, p0, 0.3, 0.55), (ts + life * 0.35, p0.lerp(p1, 0.6), 1.0, 0.4),
                              (ts + life, p1, 1.35, 0.0)):
            o.location = p; o.scale = (sc_,) * 3
            o.keyframe_insert("location", frame=F(t)); o.keyframe_insert("scale", frame=F(t)); _col(o, rgb, al, F(t))
        objs.append(o)
    return objs

def rings(F, at, t0, t1, every=0.3, r0=0.2, r1=1.4, life=0.8, rgb=(1.0, 1.0, 1.0), face=None, emit=3.0):
    """face: a direction the rings face (e.g. toward the camera); None = flat on the ground."""
    m = _mat("FX_ring", emit=emit); objs = []; t = t0
    while t <= t1:
        bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.014, major_segments=64, minor_segments=8)
        o = bpy.context.object; o.name = "FX_ring"; o.data.materials.append(m); o.visible_shadow = False
        o.location = at
        if face is not None:
            o.rotation_euler = Vector(face).to_track_quat("Z", "Y").to_euler()
        for tt, rr, al in ((t - 0.01, 0.001, 0.0), (t, r0, 0.85), (t + life, r1, 0.0)):
            o.scale = (rr, rr, rr); o.keyframe_insert("scale", frame=F(tt)); _col(o, rgb, al, F(tt))
        objs.append(o); t += every
    return objs

def flame(F, at, t0, t1, length=0.35, r=0.09, seed=3):
    rnd = random.Random(seed); objs = []
    for k, (rgb, s) in enumerate((((1.0, 0.28, 0.03), 1.0), ((1.0, 0.55, 0.10), 0.7), ((1.0, 0.85, 0.45), 0.4))):
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=r * s, radius2=0.0, depth=length * s, location=Vector(at) + Vector((0, 0, length * s / 2)))
        o = bpy.context.object; o.name = "FX_flame"; o.data.materials.append(_mat("FX_flame", emit=2.2)); o.visible_shadow = False
        bpy.ops.object.shade_smooth()
        t = t0
        while t <= t1:
            o.scale = (1 + rnd.uniform(-0.12, 0.12), 1 + rnd.uniform(-0.12, 0.12), 1 + rnd.uniform(-0.2, 0.25))
            o.keyframe_insert("scale", frame=F(t)); _col(o, rgb, 1.0, F(t)); t += 0.08
        objs.append(o)
    return objs

def falling(F, origin, t0, n=12, every=0.07, spread=0.8, size=(0.12, 0.02, 0.12), rgb=(0.85, 0.3, 0.2), floor=0.0, g=9.8, seed=5):
    rnd = random.Random(seed); m = _mat("FX_debris", rough=0.5); objs = []
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(size=1); o = bpy.context.object; o.name = "FX_debris"; o.scale = size
        o.data.materials.append(m)
        p0 = Vector(origin) + Vector((rnd.uniform(-spread, spread), rnd.uniform(-spread, spread) * 0.4, 0))
        vx, vy = rnd.uniform(-0.6, 0.6), rnd.uniform(-0.3, 0.3); spin = [rnd.uniform(-9, 9) for _ in range(3)]
        ts = t0 + i * every; tl = math.sqrt(2 * max(0.01, p0.z - floor - size[2] / 2) / g)
        steps = 10
        for k in range(steps + 1):
            u = tl * k / steps
            o.location = (p0.x + vx * u, p0.y + vy * u, p0.z - 0.5 * g * u * u)
            o.rotation_euler = [s_ * u for s_ in spin]
            o.keyframe_insert("location", frame=F(ts + u)); o.keyframe_insert("rotation_euler", frame=F(ts + u))
        o.location.z = floor + size[2] / 2; o.rotation_euler = (0, 0, spin[2] * tl)
        o.keyframe_insert("location", frame=F(ts + tl + 0.02)); o.keyframe_insert("rotation_euler", frame=F(ts + tl + 0.02))
        _col(o, rgb, 0.0, F(ts - 0.01)); _col(o, rgb, 1.0, F(ts))
        objs.append(o)
    return objs

def bubbles(F, box, t0, t1, n=30, r=0.04, speed=0.5, seed=9):
    """box = (x0, x1, y0, y1, z0, z1)."""
    rnd = random.Random(seed); m = _mat("FX_bubble", glossy=True); objs = []
    for i in range(n):
        o = _blob("FX_bubble", r * rnd.uniform(0.5, 1.3), sub=2); o.data.materials.append(m); o.visible_shadow = False
        x, y = rnd.uniform(box[0], box[1]), rnd.uniform(box[2], box[3]); z0 = rnd.uniform(box[4], box[5])
        ph = rnd.uniform(0, 6.3); start = t0 + rnd.uniform(0, max(0.01, t1 - t0) * 0.5); t = start
        _col(o, (0.85, 0.95, 1.0), 0.0, F(start - 0.01))
        while t <= t1:
            u = t - start
            o.location = (x + 0.04 * math.sin(6 * u + ph), y, z0 + speed * u); o.keyframe_insert("location", frame=F(t))
            t += 0.1
        _col(o, (0.85, 0.95, 1.0), 0.9, F(start)); _col(o, (0.85, 0.95, 1.0), 0.0, F(t1))
        objs.append(o)
    return objs
