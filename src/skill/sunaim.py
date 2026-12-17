"""Per-shot sun placement and the cool fill (kit idea: aimSun / LIT.daylight).

aim_sun_dir(): the direction TO the sun that puts it beyond the subject as seen from the shot's first camera key,
`az` rad to the right of the view line and `el` rad high, so cast shadows run from the feet toward the lens.
cool_fill(): a shadowless cool sun from the side opposite the key (or from the camera's side when the sun is behind the
subject), so shaded faces of the set read blue-violet instead of muddy (the golden-hour look).
"""
import bpy, math
from mathutils import Vector

def aim_sun_dir(cam_pos, look, az=0.6, el=0.55):
    v = Vector(look) - Vector(cam_pos); v.z = 0; v.normalize()       # view line on the ground
    a = math.atan2(v.y, v.x) - az                                     # + az = to the right of frame
    return Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el))).normalized()

def cool_fill(link, sun_dir, energy=1.0, color=(0.50, 0.60, 1.0), el=0.12, from_dir=None):
    """from_dir: horizontal direction TO the fill (defaults to the far side from the sun)."""
    if from_dir is None:
        from_dir = Vector((-sun_dir.x, -sun_dir.y, 0))
    h = Vector((from_dir.x, from_dir.y, 0)).normalized()
    d = Vector((h.x * math.cos(el), h.y * math.cos(el), math.sin(el))).normalized()
    ld = bpy.data.lights.new("CoolFill", "SUN"); ld.energy = energy; ld.color = color; ld.use_shadow = False
    ld.specular_factor = 0.0
    o = link(bpy.data.objects.new("CoolFill", ld))
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o
