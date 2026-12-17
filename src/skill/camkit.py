"""The three optional camera ideas from the 3d-cutout-shorts kit, on top of OUR camera engine (bezier keys, DOF, blur).

1. frame_shot(): auto-framing. Say a shot size ('close' | 'medium' | 'full' | 'wide'), an orbit yaw and an angle
   ('eye' | 'low' | 'high' | 'top'); it returns the camera position and look-at point that put the head at that size,
   at `head_at` down the frame (clear of the caption band at 64-77 %), at `x` across the frame.
2. Rhythm rules (see RHYTHM): a settled start, one eased move of 0.5-0.9 s, then a slow drift hold of 1.1-2.5 s.
3. wobble(): a tiny always-on handheld sway (about 0.18 deg) so even drifts feel filmed by a person.
Not used unless the build is run with --cam kit; our default camera is unchanged.
"""
import math
from mathutils import Vector

SHOT_SIZE = {"close": 0.36, "medium": 0.22, "full": 0.14, "wide": 0.08}   # head height / frame height
ANGLES = {"eye": None, "low": "low", "high": 38, "top": 60}
RHYTHM = dict(settle=0.45, move=(0.5, 0.9), hold=(1.1, 2.5), drift=0.03, moves_per_min=(15, 20))

def vfov(lens, sensor=36.0):
    return 2 * math.atan(sensor / 2 / lens)      # sensor fit AUTO on a vertical frame -> the sensor spans the height

def frame_shot(subject=(0, 0, 0), head_z=1.535, head_d=0.54, size="medium", yaw=0.0, angle="eye", x=0.5,
               head_at=None, lens=28.0, aspect=1080 / 1920, height=None):
    """yaw in degrees: 0 = camera on -y looking +y; + swings the camera round to the right (counter-clockwise)."""
    frac = SHOT_SIZE[size] if isinstance(size, str) else size
    if head_at is None:
        head_at = 0.38 if angle == "low" else min(0.44, 0.62 - frac * 0.6)
    tv = math.tan(vfov(lens) / 2); th = tv * aspect
    c = Vector(subject); head = c + Vector((0, 0, head_z))
    yr = math.radians(yaw)
    fwd = Vector((-math.sin(yr), math.cos(yr), 0))                   # camera looks along fwd
    el = math.radians(ANGLES[angle]) if isinstance(ANGLES.get(angle), (int, float)) else None
    h = c.z + 0.42 if angle == "low" else (height if height is not None else
        c.z + (head_z - 0.25 if frac >= SHOT_SIZE["medium"] else 1.0 if frac >= SHOT_SIZE["full"] else 1.6))

    def place(d):
        dd = d if el is None else d * math.cos(el)
        pos = c - fwd * dd
        pos.z = h if el is None else head.z + d * math.sin(el)
        dv = head - pos; dh = math.hypot(dv.x, dv.y)
        pitch = math.atan2(dv.z, dh) - math.atan((0.5 - head_at) * 2 * tv)
        psi = math.atan2(dv.x, dv.y) + math.atan((0.5 - x) * 2 * th)
        look = pos + Vector((math.sin(psi) * math.cos(pitch), math.cos(psi) * math.cos(pitch), math.sin(pitch))) * dh
        return pos, look

    def fits(pos, look):
        f = (look - pos).normalized(); r = f.cross(Vector((0, 0, 1))).normalized(); u = r.cross(f)
        def proj(p):
            v = p - pos; z = v.dot(f)
            return (v.dot(r) / z / th, v.dot(u) / z / tv)
        l = proj(head - r * head_d * 0.55)[0]; rr = proj(head + r * head_d * 0.55)[0]
        top = proj(head + Vector((0, 0, head_d * 0.5 + 0.12)))[1]
        return l > -0.9 and rr < 0.9 and top < 0.92

    d = head_d / (2 * tv * frac); pos, look = place(d)
    for _ in range(40):
        if fits(pos, look):
            break
        d *= 1.05; pos, look = place(d)
    return tuple(pos), tuple(look)

def drift(key, vec, dt):
    """A hold key: the same framing moved by `vec` (m/s) for dt seconds (camera and look move together)."""
    p, g = key; v = Vector(vec) * dt
    return tuple(Vector(p) + v), tuple(Vector(g) + v)

def wobble(cam, fps, amp_deg=0.18, seed=0.0):
    """Handheld sway as drivers on the camera's local rotation (camera must be parented to the tracking rig)."""
    s = seed; t = f"(frame/{fps})"
    exprs = {  # local X = pitch, local Y = yaw, local Z = roll
        0: f"radians({amp_deg}*(0.6*sin({t}*{0.51*2*math.pi:.5f}+{s+3})+0.4*sin({t}*{1.31*2*math.pi:.5f}+{s+4})))",
        1: f"radians({amp_deg}*(0.6*sin({t}*{0.43*2*math.pi:.5f}+{s+1})+0.4*sin({t}*{1.07*2*math.pi:.5f}+{s+2})))",
        2: f"radians({amp_deg*0.5}*sin({t}*{0.37*2*math.pi:.5f}+{s+5}))",
    }
    for idx, e in exprs.items():
        fc = cam.driver_add("rotation_euler", idx); fc.driver.type = "SCRIPTED"; fc.driver.expression = e
