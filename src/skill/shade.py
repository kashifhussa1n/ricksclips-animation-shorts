"""Cast shade on cards (kit idea: a character in a tree's or building's shadow goes down to its shade colour, never black).

EEVEE has no shadow linking, so the card cannot take real shadows without its own sun-facing shadow twin darkening it.
Instead we ray-cast toward the sun from points on the character (twin and cards hidden), every STEP seconds, and key an
object property "cast" (0 = in sun, 1 = in shadow) on every visible card. The card shader reads it (Attribute node,
type Object) and blends toward min(L, CAST_K * shade).
"""
import bpy, math
from mathutils import Vector

STEP = 0.1          # seconds between samples
JITTER = 0.012      # rad: spread of the rays (soft entry into a shadow)

# sample points in character space (x, z), per group of cards
POINTS = {
    "head": [(0, 1.62), (-0.17, 1.53), (0.17, 1.53), (0, 1.40)],
    "body": [(0, 1.15), (-0.12, 0.95), (0.12, 0.95), (0, 0.70), (0, 0.35)],
}

def blocked(sc, dg, o, d, dist=500.0):
    """True if something that casts shadows lies toward the sun (skips the haze box, probes and other non-casters)."""
    for _ in range(6):
        ok, loc, nrm, idx, ob, mtx = sc.ray_cast(dg, o, d, distance=dist)
        if not ok:
            return False
        if ob.visible_shadow and ob.type == "MESH":
            return True
        dist -= (loc - o).length; o = loc + d * 0.01
    return False

def bake(sc, root, groups, sun_dir, hide, F, dur, fps):
    """groups: {"head": [objs], "body": [objs]}; hide: objects ignored by the rays (character, twin, leaves)."""
    was = [(o, o.hide_viewport) for o in hide]
    for o in hide:
        o.hide_viewport = True
    for objs in groups.values():
        for o in objs:
            o["cast"] = 0.0
    rays = [Vector(sun_dir).normalized()]
    side = rays[0].cross(Vector((0, 0, 1))).normalized(); up = side.cross(rays[0]).normalized()
    for a in (0, math.pi / 2, math.pi, 1.5 * math.pi):
        rays.append((rays[0] + (side * math.cos(a) + up * math.sin(a)) * JITTER).normalized())
    n = int(round(dur / STEP)) + 1
    report = []
    for i in range(n):
        t = i * STEP
        sc.frame_set(int(round(F(t))))
        dg = bpy.context.evaluated_depsgraph_get()
        M = root.matrix_world
        vals = {}
        for g, pts in POINTS.items():
            hit = tot = 0
            for (x, z) in pts:
                p = M @ Vector((x, 0, z))
                for d in rays:
                    hit += blocked(sc, dg, p + d * 0.05, d); tot += 1
            vals[g] = hit / tot
        for g, objs in groups.items():
            for o in objs:
                o["cast"] = vals[g]
                o.keyframe_insert('["cast"]', frame=F(t))
        report.append((t, vals))
    for o, h in was:
        o.hide_viewport = h
    shaded = [r for r in report if max(r[1].values()) > 0]
    print(f"CAST-SHADE baked {n} samples; in shadow at {len(shaded)} of them", flush=True)
    return report
