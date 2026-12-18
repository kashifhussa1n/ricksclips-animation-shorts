"""Draw the Tea Duel cast and props as cut-out card parts (same system as draw_character.py).

Each character gets its own folder under assets/tea_v5/<id>/ with head, face_<emotion>, body, arm_L, arm_R
(and body_kneel where needed), plus sweat and shock_lines, and a parts.json with rectangles, pivots and rig points.
Props go to assets/tea_v5/props/.  Afterwards bake the dome normals for every folder (make_normals.py).

Run:  .venv\\Scripts\\python src\\draw_tea_cast.py assets\\tea
"""
import json, math, os, sys
import cv2
import numpy as np

ROOT_OUT = sys.argv[1] if len(sys.argv) > 1 else "assets/tea_v5"
PPM, SS = 2000, 2
S = PPM * SS
OUTLINE = 0.027

def bgra(hexs, a=255):
    hexs = hexs.lstrip("#"); r, g, b = (int(hexs[i:i + 2], 16) for i in (0, 2, 4))
    return (b, g, r, a)

def shade_of(col, k=0.72):
    return (int(col[0] * k), int(col[1] * k), int(col[2] * k), 255)

LINE = (14, 12, 22, 255)
SKIN, WHITE = bgra("#FCF9F4"), bgra("#FFFFFF")
MOUTH, TONGUE, SWEATC = bgra("#7A1F22"), bgra("#F08A8A"), bgra("#8ED6F6")
BLUSH = bgra("#F3AFA8")

class Canvas:
    def __init__(self, out, name, x0, x1, z0, z1, pivot=None):
        self.out, self.name, self.x0, self.x1, self.z0, self.z1 = out, name, x0, x1, z0, z1
        self.w, self.h = int(round((x1 - x0) * S)), int(round((z1 - z0) * S))
        self.img = np.zeros((self.h, self.w, 4), np.uint8)
        self.pivot = pivot or ((x0 + x1) / 2, z0)
    def p(self, x, z):
        return (int(round((x - self.x0) * S)), int(round((self.z1 - z) * S)))
    def pts(self, xz):
        return np.array([self.p(x, z) for x, z in xz], np.int32)
    def px(self, m):
        return max(1, int(round(m * S)))
    def mask(self, poly, grow=0):
        m = np.zeros(self.img.shape[:2], np.uint8); cv2.fillPoly(m, [self.pts(poly)], 255, cv2.LINE_AA)
        if grow < 0:
            m = cv2.erode(m, np.ones((self.px(-grow),) * 2, np.uint8))
        return m
    def save(self, parts):
        small = cv2.resize(self.img, (self.w // SS, self.h // SS), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(self.out, self.name + ".png"), small)
        parts[self.name] = dict(rect=[self.x0, self.x1, self.z0, self.z1], pivot=list(self.pivot))

def fill_outlined(c, xz, color, outline=OUTLINE):
    pts = c.pts(xz)
    cv2.polylines(c.img, [pts], True, LINE, c.px(outline), cv2.LINE_AA)
    cv2.fillPoly(c.img, [pts], color, cv2.LINE_AA)

def fill(c, xz, color):
    cv2.fillPoly(c.img, [c.pts(xz)], color, cv2.LINE_AA)

def outline(c, xz, w=OUTLINE, closed=True):
    cv2.polylines(c.img, [c.pts(xz)], closed, LINE, c.px(w), cv2.LINE_AA)

def stroke(c, xz, color, width, closed=False):
    pts = c.pts(xz)
    cv2.polylines(c.img, [pts], closed, color, c.px(width), cv2.LINE_AA)
    r = c.px(width) // 2
    if not closed:
        for q in (pts[0], pts[-1]):
            cv2.circle(c.img, tuple(int(v) for v in q), r, color, -1, cv2.LINE_AA)

def noodle(c, xz, color, width, ol=OUTLINE * 0.5):
    stroke(c, xz, LINE, width + 2 * ol); stroke(c, xz, color, width)

def chaikin(xz, n=3, closed=True):
    pts = list(xz)
    for _ in range(n):
        out = []
        rng = len(pts) if closed else len(pts) - 1
        for i in range(rng):
            a, b = np.array(pts[i]), np.array(pts[(i + 1) % len(pts)])
            out += [tuple(0.75 * a + 0.25 * b), tuple(0.25 * a + 0.75 * b)]
        pts = out if closed else [pts[0]] + out + [pts[-1]]
    return pts

def ell(cx, cz, a, b, t0=0, t1=2 * math.pi, n=80):
    return [(cx + a * math.cos(t), cz + b * math.sin(t)) for t in np.linspace(t0, t1, n)]

def clipped(c, color, poly, clipmask, alpha=1.0):
    """Paint poly in color, only inside clipmask (uint8)."""
    t = np.zeros_like(c.img); cv2.fillPoly(t, [c.pts(poly)], color, cv2.LINE_AA)
    m = (t[..., 3:4] / 255.0) * (clipmask[..., None] / 255.0) * alpha
    a0 = c.img[..., 3:4] / 255.0
    a1 = a0 + m * (1 - a0)                       # paint can also land on empty card (face washes)
    rgb = (c.img[..., :3] * a0 * (1 - m) + t[..., :3] * m) / np.maximum(a1, 1e-6)
    c.img[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    c.img[..., 3] = (a1[..., 0] * 255).astype(np.uint8)

def clipped_stroke(c, color, xz, width, clipmask):
    t = np.zeros_like(c.img); cv2.polylines(t, [c.pts(xz)], False, color, c.px(width), cv2.LINE_AA)
    m = (t[..., 3:4] / 255.0) * (clipmask[..., None] / 255.0)
    a0 = c.img[..., 3:4] / 255.0
    a1 = a0 + m * (1 - a0)
    rgb = (c.img[..., :3] * a0 * (1 - m) + t[..., :3] * m) / np.maximum(a1, 1e-6)
    c.img[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    c.img[..., 3] = (a1[..., 0] * 255).astype(np.uint8)

def rot(pts, cx, cz, deg):
    a = math.radians(deg); ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (z - cz) * sa, cz + (x - cx) * sa + (z - cz) * ca) for x, z in pts]

# ------------------------------------------------------------------ pen-tool ink (Gus-style hand-drawn strokes)
def _resample(pts, n):
    p = np.array(pts, float); d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    if d[-1] <= 0:
        return np.repeat(p[:1], n, 0), np.linspace(0, 1, n)
    u = np.linspace(0, d[-1], n)
    return np.c_[np.interp(u, d, p[:, 0]), np.interp(u, d, p[:, 1])], u / d[-1]

def _normals(p, closed=False):
    if closed:
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    else:
        t = np.gradient(p, axis=0)
    t /= np.maximum(np.hypot(t[:, 0], t[:, 1]), 1e-9)[:, None]
    return np.c_[-t[:, 1], t[:, 0]]

def ink(c, pts, w, color=LINE, t0=0.35, t1=0.35, belly=0.0, smooth_n=3, wob=0.0, seed=0):
    """A tapered pen stroke: width grows from t0*w at the start to w, back to t1*w at the end (round caps)."""
    pts = chaikin(pts, smooth_n, closed=False) if len(pts) > 2 and smooth_n else pts
    p, u = _resample(pts, 120)
    if wob:
        nrm = _normals(p); r = np.random.default_rng(seed); ph = r.uniform(0, 6.3, 2)
        p = p + nrm * (wob * (np.sin(u * 5.3 + ph[0]) * 0.6 + np.sin(u * 9.1 + ph[1]) * 0.4))[:, None]
    ramp_in = t0 + (1 - t0) * np.clip(u / 0.35, 0, 1) ** 0.7
    ramp_out = t1 + (1 - t1) * np.clip((1 - u) / 0.35, 0, 1) ** 0.7
    hw = w / 2 * np.minimum(ramp_in, ramp_out) * (1 + belly * np.sin(math.pi * u))
    nrm = _normals(p)
    L = p + nrm * hw[:, None]; R = p - nrm * hw[:, None]
    cv2.fillPoly(c.img, [c.pts(np.r_[L, R[::-1]])], color, cv2.LINE_AA)
    for q, r in ((p[0], hw[0]), (p[-1], hw[-1])):
        cv2.circle(c.img, c.p(*q), c.px(r), color, -1, cv2.LINE_AA)

def wobble(pts, amp, seed=0, lobes=(2, 3, 5)):
    """Hand-drawn variation for a closed outline: push points in and out along their normals."""
    p = np.array(pts, float); n = len(p); nrm = _normals(p, closed=True)
    r = np.random.default_rng(seed); th = np.linspace(0, 2 * math.pi, n, endpoint=False)
    off = sum(r.uniform(0.5, 1.0) * np.sin(k * th + r.uniform(0, 6.3)) for k in lobes) / len(lobes)
    return [tuple(q) for q in p + nrm * (amp * off)[:, None]]

def blob(cx, cz, a, b, amp=0.0, seed=0, n=90, ang=0.0):
    """An oval that is not a perfect oval."""
    pts = ell(cx, cz, a, b, 0, 2 * math.pi, n)[:-1]
    if amp:
        pts = wobble(pts, amp * min(a, b), seed, (2, 3))
    return rot(pts, cx, cz, ang) if ang else pts

def inked_shape(c, pts, fill_col, w, closed_ink=True):
    """Fill a shape, then ink its outline with a slightly varying pen width."""
    cv2.fillPoly(c.img, [c.pts(pts)], fill_col, cv2.LINE_AA)
    p = np.array(pts + [pts[0]], float)
    pr, u = _resample(p, 160)
    nrm = _normals(pr)
    hw = w / 2 * (1 + 0.18 * np.sin(u * 2 * math.pi * 2 + 0.7))
    L = pr + nrm * hw[:, None]; R = pr - nrm * hw[:, None]
    for i in range(len(pr) - 1):
        quad = np.array([L[i], L[i + 1], R[i + 1], R[i]])
        cv2.fillPoly(c.img, [c.pts(quad)], LINE, cv2.LINE_AA)

# ======================================================================== heads
HC = (0.0, 1.535)
EY, BRZ, MZ, EX = 1.505, 1.585, 1.405, 0.078

def head_shape(ha=0.205, hb=0.215, jaw=0.05, crown=0.07, grow=0.0, square=0.0):
    pts = []
    for t in np.linspace(0, 2 * math.pi, 160, endpoint=False):
        st, ct = math.sin(t), math.cos(t)
        x = (ha + grow) * ct * (1 + crown * st)
        if square:
            x *= 1 + square * (1 - abs(st)) * (st < 0)
        z = (hb + grow) * st * (1 - jaw * max(0, -st))
        xr = x * math.cos(math.radians(3)) - z * math.sin(math.radians(3))
        zr = x * math.sin(math.radians(3)) + z * math.cos(math.radians(3))
        pts.append((HC[0] + xr, HC[1] + zr))
    return pts

class Char:
    def __init__(self, cid, spec):
        self.cid, self.spec = cid, spec
        self.out = os.path.join(ROOT_OUT, cid); os.makedirs(self.out, exist_ok=True)
        self.parts = {}
        hr = spec.get("head_rect", (-0.27, 0.27, 1.27, 1.81))
        self.hr = hr
        hs = spec.get("head", {})
        self.seed = sum(map(ord, cid)) * 7
        self.hshape = lambda g=0.0: wobble(head_shape(grow=g, **hs), 0.0075, self.seed)

    def C(self, name, x0, x1, z0, z1, pivot=None):
        return Canvas(self.out, name, x0, x1, z0, z1, pivot)

    def save(self, c):
        c.save(self.parts)

    def write(self, rig):
        with open(os.path.join(self.out, "parts.json"), "w") as fh:
            json.dump(dict(ppm=PPM, parts=self.parts, rig=rig), fh, indent=1)
        print("wrote", len(self.parts), "parts to", self.out)

def draw_head(ch):
    sp = ch.spec; x0, x1, z0, z1 = ch.hr
    c = ch.C("head", x0, x1, z0, z1, pivot=(0.0, 1.32))
    hair = sp.get("hair")
    HAIR = bgra(sp.get("hair_col", "#2A2230"))
    # things behind the head
    if hair == "samurai":            # high ponytail sweeping up and back
        tail = chaikin([(0.02, 1.74), (0.07, 1.80), (0.10, 1.90), (0.17, 1.97), (0.21, 1.94), (0.16, 1.88), (0.13, 1.78), (0.08, 1.71)], 3)
        fill_outlined(c, tail, HAIR)
        for k in range(3):
            stroke(c, [(0.08 + k * 0.025, 1.77 + k * 0.01), (0.15 + k * 0.012, 1.92 - k * 0.02)], shade_of(HAIR, 1.8), 0.004)
    if hair == "bun":
        fill_outlined(c, ell(0.0, 1.79, 0.085, 0.07), HAIR)
        stroke(c, [(-0.13, 1.84), (0.13, 1.76)], bgra("#C8402F"), 0.012)
        fill_outlined(c, ell(0.135, 1.757, 0.016, 0.016), bgra("#F2C14B"), 0.006)
    if hair == "lord":               # tall black lacquer hat (eboshi), leaning back
        hat = chaikin([(-0.13, 1.66), (-0.12, 1.85), (-0.06, 2.04), (0.03, 2.12), (0.11, 2.09), (0.15, 1.96), (0.15, 1.66)], 3)
        fill_outlined(c, hat, bgra("#17151C"))
        stroke(c, [(-0.07, 1.90), (0.10, 1.96)], bgra("#3A3645"), 0.008)
    # skin
    shape = ch.hshape()
    fill_outlined(c, shape, SKIN, OUTLINE * 1.15)
    mask = c.mask(ch.hshape(-0.006))
    inside = cv2.erode(mask, np.ones((3, 3), np.uint8))
    # baked violet under the chin and around the lower rim (the lit side is added by the shader in Blender)
    zs = c.z1 - (np.arange(c.h) + 0.5) / S
    bottom = np.clip((1.50 - zs) / 0.18, 0, 1)[:, None] ** 1.4
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5) / S
    edge = 1 - np.clip(dist / 0.06, 0, 1)
    wgt = np.maximum(bottom * 0.62, edge * (0.18 + 0.45 * bottom)) * (mask / 255.0)
    wgt = cv2.GaussianBlur(wgt.astype(np.float32), (0, 0), c.px(0.01)) * (mask / 255.0)
    SH = bgra("#B9AEE4")
    for chn in range(3):
        c.img[..., chn] = (c.img[..., chn] * (1 - wgt) + SH[chn] * wgt).astype(np.uint8)
    if sp.get("blush"):
        for s in (-1, 1):
            clipped(c, BLUSH, ell(s * 0.125, 1.445, 0.035, 0.018), inside, 0.85)
    # hair styles inside the head
    if hair == "sen":                # chunky hair cap with notched bangs and side hair, small topknot (Gus style)
        bangs = [(0.30, 1.47), (0.205, 1.47), (0.19, 1.56), (0.165, 1.63), (0.12, 1.655), (0.088, 1.622), (0.05, 1.662),
                 (0.0, 1.650), (-0.032, 1.618), (-0.07, 1.660), (-0.12, 1.650), (-0.165, 1.625), (-0.19, 1.56), (-0.205, 1.47),
                 (-0.30, 1.47), (-0.30, 1.95), (0.30, 1.95)]
        clipped(c, HAIR, bangs, inside)
        clipped_stroke(c, shade_of(HAIR, 2.4), ell(-0.02, 1.66, 0.13, 0.07, 0.35, 1.25, 20), 0.012, inside)
    elif hair in ("samurai", "lord", "headband", "bun", "ronin", "kasa"):
        hl = 1.615 if hair != "samurai" else 1.632
        cap = [(-0.3, hl - 0.04)] + [(x, hl + 0.012 * math.cos(x * 22) - (0.03 if abs(x) < 0.03 and hair == "samurai" else 0)) for x in np.linspace(-0.2, 0.2, 40)] + [(0.3, hl - 0.04), (0.3, 1.9), (-0.3, 1.9)]
        clipped(c, HAIR, cap, inside)
        if hair == "samurai":        # long side locks framing the face
            for s in (-1, 1):
                lock = chaikin([(s * 0.10, 1.63), (s * 0.165, 1.61), (s * 0.20, 1.50), (s * 0.195, 1.36), (s * 0.165, 1.43), (s * 0.14, 1.53)], 2)
                clipped(c, HAIR, lock, inside)
            clipped_stroke(c, shade_of(HAIR, 2.6), ell(0.03, 1.66, 0.12, 0.07, 0.4, 1.3, 20), 0.010, inside)
        if hair == "ronin":
            for s in (-1, 1):
                clipped(c, HAIR, [(s * 0.17, 1.62), (s * 0.30, 1.62), (s * 0.30, 1.42), (s * 0.19, 1.45)], inside)
    elif hair == "master":           # bald with forehead wrinkles and a tiny white topknot
        for k in range(3):
            stroke(c, ell(0.0, 1.565 + k * 0.022, 0.06 - k * 0.008, 0.012, 0.4, math.pi - 0.4, 20), shade_of(SKIN, 0.78), 0.004)
        fill_outlined(c, chaikin([(-0.02, 1.745), (0.0, 1.79), (0.035, 1.785), (0.02, 1.745)], 3), WHITE, OUTLINE * 0.8)
    if hair == "sen":
        knot = chaikin([(-0.045, 1.738), (-0.04, 1.775), (0.035, 1.79), (0.07, 1.772), (0.03, 1.755), (0.025, 1.738)], 3)
        fill_outlined(c, knot, HAIR, OUTLINE * 0.9)
    if hair == "samurai":
        fill_outlined(c, [(0.0, 1.73), (0.06, 1.745), (0.07, 1.715), (0.01, 1.70)], bgra("#C8402F"), OUTLINE * 0.6)
    if hair == "ronin":
        fill_outlined(c, chaikin([(-0.03, 1.74), (0.0, 1.785), (0.04, 1.775), (0.03, 1.735)], 3), HAIR, OUTLINE * 0.8)
    if hair == "headband":
        band = [(-0.30, 1.585), (0.30, 1.605), (0.30, 1.645), (-0.30, 1.625)]
        clipped(c, WHITE, band, inside)
        for zz in (1.585, 1.625):
            clipped_stroke(c, LINE, [(-0.3, zz), (0.3, zz + 0.02)], 0.005, inside)
        fill_outlined(c, [(0.19, 1.62), (0.26, 1.58), (0.25, 1.56), (0.18, 1.60)], WHITE, OUTLINE * 0.6)
    if sp.get("scar"):               # a bold red scar across the right eye
        ink(c, [(0.112, 1.625), (0.094, 1.52), (0.078, 1.43)], 0.014, bgra("#C8302A"), t0=0.5, t1=0.3)
    if sp.get("moustache"):          # thick drooping moustache + a pointed goatee
        ink(c, [(-0.075, 1.418), (-0.04, 1.447), (0.0, 1.452), (0.04, 1.447), (0.075, 1.418)], 0.024, HAIR, t0=0.25, t1=0.25, belly=0.2)
        fill(c, chaikin([(-0.018, 1.352), (0.018, 1.352), (0.0, 1.29)], 1), HAIR)
    if sp.get("beard") == "master":
        for s in (-1, 1):
            curl = chaikin([(s * 0.0, 1.43), (s * 0.07, 1.445), (s * 0.13, 1.40), (s * 0.10, 1.39), (s * 0.06, 1.42), (s * 0.0, 1.415)], 2)
            fill_outlined(c, curl, WHITE, OUTLINE * 0.6)
    if hair == "kasa":               # straw hat over the top
        hat = [(-0.37, 1.655), (0.37, 1.655), (0.05, 1.87), (-0.05, 1.87)]
        hat = chaikin(hat, 2)
        fill_outlined(c, hat, bgra("#D9B878"))
        hm = c.mask(hat, -0.006)
        for x in np.linspace(-0.32, 0.32, 9):
            clipped_stroke(c, shade_of(bgra("#D9B878"), 0.72), [(0.0, 1.88), (x, 1.655)], 0.005, hm)
    cv2.polylines(c.img, [c.pts(shape)], True, LINE, c.px(OUTLINE * 1.15), cv2.LINE_AA)
    if sp.get("beard") == "master":  # long white beard over the chin and chest
        beard = chaikin([(-0.13, 1.42), (-0.15, 1.30), (-0.10, 1.12), (-0.04, 0.96), (0.0, 0.92), (0.05, 0.97), (0.11, 1.13), (0.15, 1.30), (0.13, 1.42), (0.06, 1.395), (0.0, 1.40), (-0.06, 1.395)], 3)
        fill_outlined(c, beard, WHITE)
        bm = c.mask(beard, -0.008)
        for s in (-1, 0, 1):
            clipped_stroke(c, bgra("#D8D6E4"), [(s * 0.06, 1.34), (s * 0.04, 1.15), (s * 0.015, 1.0)], 0.006, bm)
        fill(c, ell(0.0, 1.402, 0.022, 0.012), bgra("#3A1E22"))
    ch.save(c)
    return mask

# --------------------------------------------------------------- faces (Gus style: pen strokes, thick-ringed eyes)
EYE_RING = 0.015          # thick eye outlines
def brow(c, cx, cz, w, ang, th=0.022, arch=0.010, col=LINE, s=1, seed=0):
    """A tapered, slightly curved brush brow. ang tilts it (deg); the inner end is the thick one."""
    xs = np.linspace(-w / 2, w / 2, 7)
    pts = [(cx + x, cz + arch * (1 - (2 * x / w) ** 2)) for x in xs]
    pts = rot(pts, cx, cz, ang)
    if s < 0:
        pts = pts[::-1]
    ink(c, pts, th, col, t0=0.75, t1=0.30, belly=0.15, wob=0.0015, seed=seed)  # inner end first (thick)

def heavy_brow(c, cx, cz, w, ang, th=0.034, s=1, seed=0):
    brow(c, cx, cz, w, ang, th=th, arch=0.008, s=s, seed=seed)

def white_brow(c, s, lift=0.0, droop=1.0):
    """The master's huge white brows that hide his eyes."""
    cx = s * 0.085
    pts = chaikin([(cx - s * 0.075, 1.555 + lift), (cx, 1.588 + lift), (cx + s * 0.085, 1.565 + lift),
                   (cx + s * 0.115, 1.50 + lift - 0.03 * droop), (cx + s * 0.05, 1.505 + lift), (cx + s * 0.01, 1.49 + lift), (cx - s * 0.07, 1.515 + lift)], 3)
    inked_shape(c, pts, WHITE, 0.016)
    for k in range(3):
        ink(c, [(cx - s * 0.04 + s * k * 0.035, 1.567 + lift), (cx - s * 0.02 + s * k * 0.042, 1.528 + lift)], 0.006, bgra("#C9C4DE"))

def ringed_eye(c, x, z, r, px_, pz_, pr, seed, squash=1.06):
    e = blob(x, z, r, r * squash, amp=0.05, seed=seed)
    inked_shape(c, e, WHITE, EYE_RING)
    if pr:
        cv2.fillPoly(c.img, [c.pts(blob(px_, pz_, pr, pr * 1.12, amp=0.06, seed=seed + 1))], LINE, cv2.LINE_AA)

def eyes(c, kind, s, look=0.0, seed=0):
    x, z = s * EX, EY
    sd = seed + (s > 0) * 11
    if kind == "dot":               # solid black egg
        cv2.fillPoly(c.img, [c.pts(blob(x + look, z, 0.024, 0.031, amp=0.07, seed=sd))], LINE, cv2.LINE_AA)
    elif kind == "small":
        cv2.fillPoly(c.img, [c.pts(blob(x + look, z, 0.017, 0.024, amp=0.07, seed=sd))], LINE, cv2.LINE_AA)
    elif kind == "wide":            # big white eye, thick ring, centred pupil
        ringed_eye(c, x, z + 0.004, 0.044, x + look - s * 0.004, z + 0.0, 0.016, sd)
    elif kind == "tiny":            # scared: white eye, pin pupil
        ringed_eye(c, x, z + 0.004, 0.040, x + look, z + 0.002, 0.008, sd)
    elif kind == "line":
        ink(c, [(x - 0.028, z + 0.002), (x, z - 0.003), (x + 0.028, z + 0.002)], 0.013, t0=0.5, t1=0.5)
    elif kind == "happy":           # closed, curved up (^)
        ink(c, [(x - 0.032, z - 0.014), (x - 0.012, z + 0.012), (x + 0.012, z + 0.012), (x + 0.032, z - 0.014)], 0.016, t0=0.45, t1=0.45, belly=0.1)
    elif kind == "calm":            # closed, curved down, with a tiny lash flick at the outer end
        pts = [(x - 0.032, z + 0.006), (x - 0.012, z - 0.012), (x + 0.012, z - 0.012), (x + 0.032, z + 0.006)]
        ink(c, pts if s > 0 else pts[::-1], 0.015, t0=0.5, t1=0.4)
        ink(c, [(x + s * 0.030, z + 0.004), (x + s * 0.044, z + 0.014)], 0.008, t0=0.9, t1=0.3)
    elif kind == "half":            # half-lidded: pupil under a thick flat lid
        e = [(xx, zz) for xx, zz in blob(x + look, z - 0.004, 0.025, 0.028, amp=0.05, seed=sd) if zz <= z + 0.003]
        cv2.fillPoly(c.img, [c.pts(e + [(x + look + 0.025, z + 0.003), (x + look - 0.025, z + 0.003)])], LINE, cv2.LINE_AA)
        ink(c, rot([(x - 0.036, z + 0.004), (x + 0.036, z + 0.005)], x, z, -s * 3), 0.014, t0=0.6, t1=0.6)
    elif kind in ("angry", "determined"):   # D-shaped eye cut by a slanted lid
        tilt = 18 if kind == "angry" else 9
        e = blob(x + look, z - 0.004, 0.027, 0.030, amp=0.05, seed=sd)
        k = math.tan(math.radians(tilt)) * s        # lid line: higher at the outer side
        lid = lambda xx: z + 0.006 + k * (xx - x)
        cut = [(xx, min(zz, lid(xx))) for xx, zz in e]
        cv2.fillPoly(c.img, [c.pts(cut)], LINE, cv2.LINE_AA)
        ink(c, [(x - 0.038, lid(x - 0.038)), (x + 0.038, lid(x + 0.038))], 0.012, t0=0.7, t1=0.7)

def mouth(c, kind, seed=0):
    z = MZ
    if kind == "leaf":              # neutral: short thick dash
        ink(c, [(-0.028, z + 0.001), (0.0, z - 0.002), (0.028, z + 0.001)], 0.016, t0=0.7, t1=0.7)
    elif kind == "o":
        o = blob(0, z - 0.006, 0.022, 0.030, amp=0.06, seed=seed)
        inked_shape(c, o, MOUTH, 0.012)
        cv2.fillPoly(c.img, [c.pts(blob(0.003, z - 0.022, 0.013, 0.008))], TONGUE, cv2.LINE_AA)
    elif kind == "small_o":
        cv2.fillPoly(c.img, [c.pts(blob(0, z, 0.013, 0.016, amp=0.06, seed=seed))], LINE, cv2.LINE_AA)
    elif kind in ("teeth", "grit"):
        w, h = (0.13, 0.055) if kind == "teeth" else (0.12, 0.046)
        box = chaikin([(-w / 2, z + h / 2), (0, z + h / 2 + 0.004), (w / 2, z + h / 2), (w / 2 * 0.9, z - h / 2),
                       (0, z - h / 2 - 0.003), (-w / 2 * 0.9, z - h / 2)], 2)
        inked_shape(c, wobble(box, 0.0015, seed), WHITE, 0.013)
        for xx in np.linspace(-w / 2 + w / 5, w / 2 - w / 5, 4):
            ink(c, [(xx, z + h / 2 - 0.004), (xx + 0.001, z - h / 2 + 0.004)], 0.006, t0=0.8, t1=0.8, smooth_n=0)
        ink(c, [(-w / 2 + 0.006, z), (0, z + 0.002), (w / 2 - 0.006, z)], 0.006, t0=0.8, t1=0.8)
    elif kind == "smile_open":      # big D laugh: flat-ish top, round bottom, red inside, pink tongue
        w = 0.12
        top = [(xx, z + 0.020 + 0.004 * (1 - (2 * xx / w) ** 2)) for xx in np.linspace(-w / 2, w / 2, 20)]
        m = top + [(w / 2 * math.cos(t), z + 0.020 - 0.064 * math.sin(t) ** 0.9) for t in np.linspace(0.0, math.pi, 40)]
        inked_shape(c, m, MOUTH, 0.013)
        mm = c.mask(m, -0.009)
        clipped(c, TONGUE, blob(0.006, z - 0.036, 0.034, 0.018), mm)
    elif kind == "smile":
        ink(c, [(-0.048, z + 0.012), (-0.02, z - 0.008), (0.02, z - 0.008), (0.048, z + 0.012)], 0.015, t0=0.4, t1=0.4)
    elif kind == "soft_smile":
        ink(c, [(-0.032, z + 0.006), (-0.012, z - 0.006), (0.012, z - 0.006), (0.032, z + 0.006)], 0.013, t0=0.4, t1=0.4)
    elif kind == "flat":
        ink(c, [(-0.034, z), (0.0, z - 0.001), (0.034, z + 0.001)], 0.015, t0=0.6, t1=0.5)
    elif kind == "frown":           # Gus frown: a thick arch
        ink(c, [(-0.042, z - 0.014), (-0.018, z + 0.008), (0.018, z + 0.008), (0.042, z - 0.014)], 0.016, t0=0.4, t1=0.4, belly=0.15)
    elif kind == "wavy":
        ink(c, [(xx, z + 0.008 * math.sin(xx * 170)) for xx in np.linspace(-0.05, 0.05, 30)], 0.012, t0=0.5, t1=0.5, smooth_n=0)
    elif kind == "wavy_open":
        top = [(xx, z + 0.006 + 0.006 * math.sin(xx * 160)) for xx in np.linspace(-0.05, 0.05, 30)]
        bot = [(xx, z - 0.034 + 0.006 * math.sin(xx * 160)) for xx in np.linspace(0.05, -0.05, 30)]
        inked_shape(c, top + bot, MOUTH, 0.012)
        for xx in (-0.03, 0.0, 0.03):
            ink(c, [(xx, z + 0.006 + 0.006 * math.sin(xx * 160)), (xx, z - 0.004)], 0.006, smooth_n=0, t0=1, t1=0.6)
    elif kind == "smirk":
        ink(c, [(-0.036, z + 0.002), (-0.01, z - 0.006), (0.02, z - 0.002), (0.044, z + 0.018)], 0.015, t0=0.5, t1=0.35)
    elif kind in ("talk_a", "talk_b"):   # v5 lip sync: D-shaped talking mouths, half open / open (top teeth on the open one)
        w, dpt = (0.082, 0.030) if kind == "talk_a" else (0.096, 0.056)
        top = [(xx, z + 0.010 + 0.003 * (1 - (2 * xx / w) ** 2)) for xx in np.linspace(-w / 2, w / 2, 16)]
        m = top + [(w / 2 * math.cos(t), z + 0.010 - dpt * math.sin(t) ** 0.9) for t in np.linspace(0.0, math.pi, 32)]
        m = wobble(m, 0.0012, seed)
        inked_shape(c, m, MOUTH, 0.012)
        mm = c.mask(m, -0.008)
        clipped(c, TONGUE, blob(0.004, z + 0.010 - dpt * 0.80, w * 0.30, dpt * 0.32), mm)
        if kind == "talk_b":
            clipped(c, WHITE, [(-w / 2, z + 0.02), (w / 2, z + 0.02), (w / 2, z - 0.004), (-w / 2, z - 0.004)], mm)

FACE = {   # emotion -> (eyes, brow raise, brow tilt (deg, + = inner ends up), mouth, extras)
    "neutral":    ("dot", 0.0, -4, "leaf", ()),
    "blink":      ("line", -0.006, -4, "leaf", ()),
    "shock":      ("wide", 0.05, 10, "o", ()),
    "gasp":       ("wide", 0.045, 10, "o", ()),
    "nervous":    ("small", 0.022, 16, "teeth", ("sweatlines",)),
    "scared":     ("tiny", 0.04, 20, "wavy_open", ()),
    "pale":       ("small", 0.02, 18, "wavy", ("pale",)),
    "calm":       ("calm", 0.0, -2, "soft_smile", ()),
    "determined": ("determined", -0.010, -16, "flat", ()),
    "relieved":   ("happy", 0.022, 14, "smile_open", ()),
    "happy":      ("happy", 0.022, 4, "smile_open", ()),
    "cold":       ("half", -0.012, -10, "frown", ()),
    "furious":    ("angry", -0.016, -26, "grit", ("flush",)),
    "smug":       ("half", 0.0, -8, "smirk", ("onebrow",)),
    "uneasy":     ("small", 0.012, 12, "wavy", ("look",)),
    "shaken":     ("tiny", 0.035, 20, "wavy_open", ()),
    "respect":    ("calm", 0.0, 0, "soft_smile", ()),
    "cheer":      ("happy", 0.03, 4, "smile_open", ()),
}

VARIANTS = ("bl", "ta", "tb")   # v5: blink (eyes shut), talk half open, talk open; the engine swaps them on the voice
def draw_face(ch, emo, headmask, var=""):
    x0, x1, z0, z1 = ch.hr
    if var == "bl" and (ch.spec.get("brows") == "white" or FACE.get(emo, ("line",))[0] in ("line", "happy", "calm")):
        return                       # eyes already shut or hidden: no blink drawing needed
    c = ch.C("face_" + emo + ("_" + var if var else ""), x0, x1, z0, z1, pivot=(0.0, 1.32))
    sp = ch.spec; bstyle = sp.get("brows", "soft"); sd = ch.seed
    inside = cv2.erode(headmask, np.ones((5, 5), np.uint8))
    if bstyle == "white":            # the master: eyes hidden under huge brows
        if emo == "sly":
            cv2.fillPoly(c.img, [c.pts(blob(0.085, 1.505, 0.017, 0.023, amp=0.06, seed=sd))], LINE, cv2.LINE_AA)
            white_brow(c, -1); white_brow(c, 1, lift=0.05, droop=0.3)
        else:
            white_brow(c, -1); white_brow(c, 1)
        mz = {"calm": "soft", "sly": "smirk", "whisper": "o"}[emo]
        if var in ("ta", "tb"):      # the master talks under his beard: a small dark mouth that opens
            r = (0.016, 0.014) if var == "ta" else (0.020, 0.026)
            cv2.fillPoly(c.img, [c.pts(blob(0, 1.400, r[0], r[1], amp=0.06, seed=sd))], LINE, cv2.LINE_AA)
            ch.save(c); return
        if mz == "soft":
            ink(c, [(-0.022, 1.414), (0.0, 1.404), (0.022, 1.414)], 0.010, t0=0.5, t1=0.5)
        elif mz == "smirk":
            ink(c, [(-0.016, 1.40), (0.01, 1.398), (0.032, 1.414)], 0.011, t0=0.6, t1=0.4)
        else:
            cv2.fillPoly(c.img, [c.pts(blob(0, 1.398, 0.015, 0.018, amp=0.06, seed=sd))], LINE, cv2.LINE_AA)
        ch.save(c); return
    ek, braise, btilt, mk, extras = FACE[emo]
    if var == "bl":
        ek = "line"
    elif var in ("ta", "tb"):
        mk = "talk_a" if var == "ta" else "talk_b"
    if "pale" in extras:             # blue-grey wash + gloom lines
        clipped(c, bgra("#8FA4C4"), ch.hshape(-0.01), inside, 0.62)
        for k, x in enumerate(np.linspace(-0.09, 0.09, 5)):
            clipped_stroke(c, bgra("#4A5A86"), [(x, 1.70), (x, 1.62 - 0.01 * (k % 2))], 0.009, inside)
    if "flush" in extras:
        for s in (-1, 1):
            clipped(c, bgra("#E2685E"), blob(s * 0.12, 1.45, 0.048, 0.026), inside, 0.7)
    look = 0.014 if "look" in extras else 0.0
    for s in (-1, 1):
        eyes(c, ek, s, look, seed=sd)
        r = braise + (0.024 if ("onebrow" in extras and s == 1) else 0)
        ang = -s * btilt                                 # + tilt raises the inner ends
        if bstyle == "heavy":
            heavy_brow(c, s * EX, BRZ + r, 0.10, ang * 0.85, s=s, seed=sd + s)
        else:
            brow(c, s * EX, BRZ + r, 0.085 if bstyle == "soft" else 0.08, ang, th=0.020 if bstyle == "soft" else 0.026, s=s, seed=sd + s)
    if "sweatlines" in extras:
        for k in range(3):
            clipped_stroke(c, bgra("#7E8FC8"), [(-0.06 + k * 0.03, 1.69), (-0.06 + k * 0.03, 1.64)], 0.007, inside)
    mouth(c, mk, seed=sd)
    ch.save(c)

# ======================================================================== bodies
def feet(c, sock="#FFFFFF", sole="#C9A36A", spread=0.085):
    for s in (-1, 1):
        fill_outlined(c, ell(s * spread, 0.026, 0.062, 0.022), bgra(sole), 0.008)
        fill_outlined(c, chaikin([(s * spread - 0.04, 0.03), (s * spread - 0.035, 0.10), (s * spread + 0.035, 0.10), (s * spread + 0.045, 0.03)], 2), bgra(sock), 0.010)
        stroke(c, [(s * spread - 0.03, 0.055), (s * spread, 0.08), (s * spread + 0.03, 0.055)], LINE, 0.006)

def hakama(c, col, kneel=False):
    if kneel:
        poly = chaikin([(-0.16, 0.93), (0.16, 0.93), (0.27, 0.50), (0.30, 0.40), (0.0, 0.38), (-0.30, 0.40), (-0.27, 0.50)], 2)
        fill_outlined(c, poly, col)
        m = c.mask(poly, -0.008)
        for x in (-0.18, -0.09, 0.0, 0.09, 0.18):
            clipped_stroke(c, shade_of(col, 0.55), [(x * 0.5, 0.92), (x, 0.42)], 0.006, m)
        return
    poly = [(-0.16, 0.93), (0.16, 0.93), (0.24, 0.10), (0.03, 0.10), (0.0, 0.32), (-0.03, 0.10), (-0.24, 0.10)]
    fill_outlined(c, poly, col)
    m = c.mask(poly, -0.008)
    for s in (-1, 1):
        for k in range(3):
            xt = s * (0.03 + k * 0.045); xb = s * (0.06 + k * 0.065)
            clipped_stroke(c, shade_of(col, 0.55), [(xt, 0.92), (xb, 0.12)], 0.006, m)

def torso(c, col, collar="#F2E6CC", width=1.0, bottom=0.90, collar2=None):
    w = width
    poly = chaikin([(-0.13 * w, 1.335), (0.13 * w, 1.335), (0.19 * w, 1.24), (0.18 * w, bottom), (-0.18 * w, bottom), (-0.19 * w, 1.24)], 2)
    fill_outlined(c, poly, col)
    m = c.mask(poly, -0.006)
    clipped(c, shade_of(col, 0.8), [(0.08, 1.4), (0.3, 1.4), (0.3, bottom), (0.1, bottom)], m)        # baked side shade
    # V collar: inner collar band, then the kimono lapel edge (left over right)
    band = [(-0.085, 1.345), (-0.05, 1.345), (0.0, 1.20), (0.05, 1.345), (0.085, 1.345), (0.0, 1.15)]
    fill_outlined(c, band, bgra(collar), 0.010)
    if collar2:
        band2 = [(-0.05, 1.345), (-0.03, 1.345), (0.0, 1.245), (0.03, 1.345), (0.05, 1.345), (0.0, 1.20)]
        fill_outlined(c, band2, bgra(collar2), 0.008)
    stroke(c, [(0.0, 1.15), (-0.06, bottom + 0.02)], LINE, 0.007)
    return poly

def obi(c, col, z=0.925, h=0.085, w=0.185, knot=True):
    poly = [(-w, z + h / 2), (w, z + h / 2), (w, z - h / 2), (-w, z - h / 2)]
    fill_outlined(c, poly, col, 0.012)
    stroke(c, [(-w + 0.01, z), (w - 0.01, z)], shade_of(col, 0.7), 0.005)
    if knot:
        fill_outlined(c, [(-0.03, z + 0.03), (0.03, z + 0.03), (0.04, z - 0.03), (-0.04, z - 0.03)], shade_of(col, 0.85), 0.008)

def sword_pair(c, big=False, grip="#6B3FA0", guard="#E2B23C", sheath="#16141C", fitting="#E2B23C"):
    """Two swords at the character's left hip (screen right): hilts forward over the obi, scabbards out and down."""
    for k, (ln, off) in enumerate(((0.62 if big else 0.46, 0.0), (0.40 if big else 0.30, 0.045))):
        a = math.radians(-34 + k * 6)
        hx, hz = 0.06 - k * 0.01, 0.955 + off * 0.4                     # guard position
        d = (math.cos(a), math.sin(a))
        gl = 0.20 if big else 0.15
        gw = 0.040 if big else 0.030; sw = 0.036 if big else 0.028
        # scabbard
        p0 = (hx, hz); p1 = (hx + d[0] * ln, hz + d[1] * ln)
        noodle(c, [p0, p1], bgra(sheath), sw)
        if big:
            for u in (0.35, 0.7, 0.97):
                q = (hx + d[0] * ln * u, hz + d[1] * ln * u)
                stroke(c, [(q[0] - d[1] * 0.02, q[1] + d[0] * 0.02), (q[0] + d[1] * 0.02, q[1] - d[0] * 0.02)], bgra(fitting), 0.010)
        # grip (toward screen left and up)
        g1 = (hx - d[0] * gl, hz - d[1] * gl)
        noodle(c, [p0, g1], bgra(grip), gw)
        for u in np.linspace(0.15, 0.85, 5 if big else 4):
            q = (hx - d[0] * gl * u, hz - d[1] * gl * u)
            stroke(c, [(q[0] - d[1] * gw * 0.45 - d[0] * 0.008, q[1] + d[0] * gw * 0.45 - d[1] * 0.008),
                       (q[0] + d[1] * gw * 0.45 + d[0] * 0.008, q[1] - d[0] * gw * 0.45 + d[1] * 0.008)], shade_of(bgra(grip), 1.6), 0.004)
        fill_outlined(c, ell(g1[0], g1[1], 0.014, 0.014), bgra(fitting), 0.006)
        # guard
        gr = 0.034 if big else 0.024
        fill_outlined(c, rot(ell(hx, hz, gr * 0.45, gr), hx, hz, math.degrees(a)), bgra(guard), 0.008)

def robe(c, col, trim=None, hem=0.12, width=1.0, sash="#6E4A2C", patches=False):
    w = width
    poly = chaikin([(-0.13 * w, 1.335), (0.13 * w, 1.335), (0.20 * w, 1.24), (0.24 * w, hem), (-0.24 * w, hem), (-0.20 * w, 1.24)], 2)
    fill_outlined(c, poly, col)
    m = c.mask(poly, -0.006)
    clipped(c, shade_of(col, 0.8), [(0.09, 1.4), (0.35, 1.4), (0.35, 0.0), (0.12, 0.0)], m)
    stroke(c, [(0.0, 1.15), (-0.08, hem + 0.01)], LINE, 0.007)
    if trim:
        clipped(c, bgra(trim), [(-0.4, hem + 0.05), (0.4, hem + 0.05), (0.4, hem), (-0.4, hem)], m)
        clipped_stroke(c, LINE, [(-0.4, hem + 0.05), (0.4, hem + 0.05)], 0.005, m)
    band = [(-0.085, 1.345), (-0.05, 1.345), (0.0, 1.20), (0.05, 1.345), (0.085, 1.345), (0.0, 1.15)]
    fill_outlined(c, band, bgra(trim or "#E9DFC9"), 0.010)
    if patches:
        clipped(c, shade_of(col, 0.75), ell(-0.12, 0.45, 0.05, 0.04), m)
        clipped_stroke(c, LINE, ell(-0.12, 0.45, 0.05, 0.04), 0.004, m)
    obi(c, bgra(sash), z=0.90, h=0.07, w=0.20 * w, knot=False)
    return poly

def draw_body(ch):
    sp = ch.spec; b = sp["body"]
    x0, x1 = (-0.40, 0.62) if b.get("swords") == "big" else (-0.40, 0.50)
    c = ch.C("body", x0, x1, -0.02, 1.38, pivot=(0.0, 0.0))
    _body(c, b, kneel=False)
    ch.save(c)
    if b.get("kneel"):
        k = ch.C("body_kneel", -0.40, 0.40, 0.30, 1.38, pivot=(0.0, 0.0))
        _body(k, b, kneel=True)
        ch.save(k)

def _body(c, b, kneel):
    t = b["type"]
    if t == "hakama":
        if not kneel:
            feet(c, b.get("sock", "#FFFFFF"), b.get("sole", "#C9A36A"))
        hakama(c, bgra(b["hakama"]), kneel)
        torso(c, bgra(b["kimono"]), collar=b.get("collar", "#F2E6CC"), collar2=b.get("collar2"))
        obi(c, bgra(b["obi"]))
        if b.get("apron"):
            ap = [(-0.13, 0.94), (0.13, 0.94), (0.15, 0.50), (-0.15, 0.50)]
            fill_outlined(c, ap, bgra(b["apron"]), 0.014)
            stroke(c, [(-0.17, 0.95), (0.17, 0.95)], bgra(b["apron"]), 0.014)
        if b.get("haori"):
            hc = bgra(b["haori"]); bot = b.get("haori_bot", 0.70) if not kneel else 0.62
            gold = bgra(b.get("haori_trim", "#D9A63A"))
            for s in (-1, 1):
                pnl = chaikin([(s * 0.135, 1.338), (s * 0.20, 1.24), (s * 0.225, bot), (s * 0.05, bot - 0.01), (s * 0.04, 1.08), (s * 0.075, 1.338)], 1)
                fill_outlined(c, pnl, hc)
                pm = c.mask(pnl, -0.012)
                clipped_stroke(c, gold, [(s * 0.082, 1.33), (s * 0.052, 1.08), (s * 0.062, bot + 0.01)], 0.010, pm)   # gold edge along the opening
                clipped_stroke(c, gold, [(s * 0.05, bot + 0.018), (s * 0.23, bot + 0.022)], 0.008, pm)                 # gold hem line
                clipped_stroke(c, shade_of(hc, 1.9), [(s * 0.16, 1.20), (s * 0.18, bot + 0.05)], 0.005, pm)         # a fold
                fill_outlined(c, ell(s * 0.125, 1.16, 0.026, 0.026), bgra(b.get("crest", "#C8402F")), 0.006)
                stroke(c, ell(s * 0.125, 1.16, 0.012, 0.012), bgra("#FFFFFF"), 0.004, closed=True)
            stroke(c, [(-0.04, 1.02), (0.0, 1.0), (0.04, 1.02)], bgra("#F4F1E8"), 0.010)
            fill_outlined(c, ell(0.0, 0.995, 0.012, 0.012), bgra("#F4F1E8"), 0.005)
        if b.get("swords") and not kneel:
            sword_pair(c, big=b["swords"] == "big", **b.get("sword_cols", {}))
    elif t == "robe":
        if not kneel:
            feet(c, b.get("sock", "#FFFFFF"), b.get("sole", "#C9A36A"), spread=0.075)
            robe(c, bgra(b["robe"]), b.get("trim"), hem=0.10, width=b.get("width", 1.0), sash=b.get("sash", "#6E4A2C"),
                 patches=b.get("patches", False))
        else:
            poly = chaikin([(-0.13, 1.335), (0.13, 1.335), (0.20, 1.24), (0.30, 0.42), (0.0, 0.38), (-0.30, 0.42), (-0.20, 1.24)], 2)
            col = bgra(b["robe"]); fill_outlined(c, poly, col)
            m = c.mask(poly, -0.006)
            clipped(c, shade_of(col, 0.8), [(0.09, 1.4), (0.4, 1.4), (0.4, 0.0), (0.12, 0.0)], m)
            band = [(-0.085, 1.345), (-0.05, 1.345), (0.0, 1.20), (0.05, 1.345), (0.085, 1.345), (0.0, 1.15)]
            fill_outlined(c, band, bgra(b.get("trim") or "#E9DFC9"), 0.010)
            stroke(c, [(0.0, 1.15), (-0.06, 0.40)], LINE, 0.007)
            obi(c, bgra(b.get("sash", "#6E4A2C")), z=0.90, h=0.07, w=0.21, knot=False)
        if b.get("fan"):
            fill_outlined(c, [(0.08, 0.93), (0.13, 1.05), (0.15, 1.04), (0.11, 0.92)], bgra("#E2B23C"), 0.008)

def draw_tail(ch):
    """The back panel of a long coat, hanging from the waist behind the legs. It is its own card so it can flap."""
    b = ch.spec["body"]
    if not b.get("haori"):
        return
    hc = bgra(b["haori"]); bot = b.get("haori_bot", 0.70) - 0.04
    c = ch.C("coat_tail", -0.34, 0.34, bot - 0.06, 1.06, pivot=(0.0, 1.0))
    hem = [(x, bot + 0.012 * math.sin(x * 40)) for x in np.linspace(0.25, -0.25, 12)]
    tail = chaikin([(-0.17, 1.03), (0.17, 1.03), (0.25, bot + 0.02)] + hem + [(-0.25, bot + 0.02)], 2)
    fill_outlined(c, tail, shade_of(hc, 0.85))
    tm = c.mask(tail, -0.01)
    for x in (-0.12, 0.0, 0.12):
        clipped_stroke(c, shade_of(hc, 2.0), [(x * 0.6, 1.0), (x, bot + 0.05)], 0.005, tm)
    clipped_stroke(c, bgra(b.get("haori_trim", "#D9A63A")), [(-0.3, bot + 0.035), (0.3, bot + 0.035)], 0.008, tm)
    ch.save(c)

def draw_arms(ch):
    a = ch.spec["arms"]; col = bgra(a["sleeve"]); cuff = a.get("cuff")
    for side, nm in ((-1, "arm_L"), (1, "arm_R")):
        c = ch.C(nm, -0.14, 0.14, -0.47, 0.05, pivot=(0.0, 0.0))
        s = side
        sl = chaikin([(-0.055 * s, 0.035), (0.06 * s, 0.035), (0.10 * s, -0.27), (0.08 * s, -0.335), (-0.05 * s, -0.345), (-0.075 * s, -0.25)], 2)
        mit = ell(0.012 * s, -0.385, 0.036, 0.04)
        fill_outlined(c, mit, WHITE, 0.012)
        fill_outlined(c, sl, col)
        m = c.mask(sl, -0.006)
        clipped(c, shade_of(col, 0.8), [(0.02 * s, 0.1), (0.2 * s, 0.1), (0.2 * s, -0.4), (0.04 * s, -0.4)], m)
        if cuff:
            clipped(c, bgra(cuff), [(-0.2, -0.30), (0.2, -0.30), (0.2, -0.36), (-0.2, -0.36)], m)
        if a.get("patch"):
            clipped(c, shade_of(col, 0.7), ell(0.03 * s, -0.17, 0.035, 0.03), m)
        outline(c, sl)
        ch.save(c)

def draw_extras(ch):
    sw = ch.C("sweat", -0.05, 0.05, -0.07, 0.07, pivot=(0.0, 0.0))
    drop = [(0.0, 0.06)] + ell(0.0, -0.02, 0.035, 0.04, math.radians(20), math.radians(-200), 50) + [(0.0, 0.06)]
    fill_outlined(sw, chaikin(drop, 2), SWEATC, 0.009)
    cv2.ellipse(sw.img, sw.p(-0.012, -0.022), (sw.px(0.007), sw.px(0.013)), -20, 0, 360, WHITE, -1, cv2.LINE_AA)
    ch.save(sw)
    sl = ch.C("shock_lines", -0.42, 0.42, 1.18, 1.98, pivot=(0.0, 1.535))
    for ang in (25, 45, 65, 115, 135, 155):
        t = math.radians(ang)
        stroke(sl, [(0.27 * math.cos(t), 1.535 + 0.29 * math.sin(t)), (0.36 * math.cos(t), 1.535 + 0.39 * math.sin(t))], LINE, 0.012)
    ch.save(sl)

ONLY = [x for x in os.environ.get("ONLY", "").split(",") if x]
def build(cid, spec, emotions):
    if ONLY and cid not in ONLY:
        return
    ch = Char(cid, spec)
    hm = draw_head(ch)
    for e in emotions:
        draw_face(ch, e, hm)
        for v in VARIANTS:
            draw_face(ch, e, hm, v)
    draw_body(ch); draw_tail(ch); draw_arms(ch); draw_extras(ch)
    ch.write(dict(shoulder=[0.15, 1.265], head=1.32, hand=[0.012, -0.385], kneel_drop=0.52))

# ======================================================================== the cast
SEN = dict(hair="sen", hair_col="#2A2230", blush=True, brows="soft", head=dict(ha=0.21, hb=0.212),
           body=dict(type="hakama", kimono="#5E9A4C", collar="#F2E6CC", obi="#C9A26A", hakama="#4A3426", swords="big",
                     sword_cols=dict(grip="#6B3FA0", guard="#E2B23C", sheath="#16141C", fitting="#E2B23C"), kneel=True),
           arms=dict(sleeve="#5E9A4C"))
SAMURAI = dict(hair="samurai", hair_col="#1C1820", brows="heavy", scar=True, moustache=True,
               head=dict(ha=0.20, hb=0.22, jaw=-0.02, square=0.10), head_rect=(-0.27, 0.27, 1.27, 2.02),
               body=dict(type="hakama", kimono="#5A5A66", collar="#F2E6CC", collar2="#C8402F", obi="#2F2A33", hakama="#3A3A44",
                         haori="#1E1B22", crest="#C8402F", swords="normal", haori_bot=0.44,
                         sword_cols=dict(grip="#B8322B", guard="#2A2A2A", sheath="#16141C", fitting="#9A9AA6"), sock="#FFFFFF", sole="#3B2A22"),
               arms=dict(sleeve="#1E1B22"))
MASTER = dict(hair="master", brows="white", beard="master", head=dict(ha=0.205, hb=0.205), head_rect=(-0.27, 0.27, 0.88, 1.82),
              body=dict(type="robe", robe="#7F93A8", trim="#E9DFC9", sash="#6E4A2C", patches=True, kneel=True),
              arms=dict(sleeve="#7F93A8", patch=True))
LORD = dict(hair="lord", hair_col="#1C1820", brows="soft", blush=True, head=dict(ha=0.225, hb=0.21, jaw=-0.04), head_rect=(-0.29, 0.29, 1.27, 2.16),
            body=dict(type="robe", robe="#6A3F9C", trim="#E2B23C", sash="#E2B23C", width=1.15, fan=True),
            arms=dict(sleeve="#6A3F9C", cuff="#E2B23C"))
TOWN_A = dict(hair="headband", hair_col="#2A2230", brows="soft", head=dict(ha=0.2, hb=0.212),
              body=dict(type="hakama", kimono="#4B5D86", obi="#9C8C6E", hakama="#5B5048", apron="#C9B48E"), arms=dict(sleeve="#4B5D86"))
TOWN_B = dict(hair="kasa", hair_col="#2A2230", brows="soft", head=dict(ha=0.2, hb=0.21), head_rect=(-0.40, 0.40, 1.27, 1.92),
              body=dict(type="hakama", kimono="#8A6A48", obi="#4A3A2C", hakama="#5A5F66"), arms=dict(sleeve="#8A6A48"))
TOWN_C = dict(hair="bun", hair_col="#231C26", brows="soft", blush=True, head=dict(ha=0.198, hb=0.205), head_rect=(-0.27, 0.27, 1.27, 1.90),
              body=dict(type="robe", robe="#B5594A", trim="#F2E6CC", sash="#E8C36A"), arms=dict(sleeve="#B5594A"))
RONIN = dict(hair="ronin", hair_col="#1C1820", brows="heavy", head=dict(ha=0.2, hb=0.215, square=0.08),
             body=dict(type="hakama", kimono="#5B4636", obi="#2F2A33", hakama="#45474F", swords="normal",
                       sword_cols=dict(grip="#3A3A3A", guard="#2A2A2A", sheath="#1E1A1A", fitting="#7A7A86")),
             arms=dict(sleeve="#5B4636"))

build("sen", SEN, ["neutral", "blink", "shock", "nervous", "scared", "pale", "calm", "determined", "relieved", "happy"])
build("samurai", SAMURAI, ["cold", "furious", "smug", "uneasy", "shaken", "respect", "shock"])
build("master", MASTER, ["calm", "sly", "whisper"])
build("lord", LORD, ["happy", "neutral"])
for cid, spec in (("townA", TOWN_A), ("townB", TOWN_B), ("townC", TOWN_C)):
    build(cid, spec, ["neutral", "gasp", "cheer"])
build("ronin", RONIN, ["cold", "nervous", "shaken"])

# ======================================================================== props
PR = os.path.join(ROOT_OUT, "props"); os.makedirs(PR, exist_ok=True)
props = {}
def P(name, x0, x1, z0, z1, pivot=(0.0, 0.0)):
    return Canvas(PR, name, x0, x1, z0, z1, pivot)

def katana(name, grip, guard, blade_len=0.78, grip_len=0.24, ornate=False):
    """Drawn pointing up, grip centre at the pivot (0,0)."""
    c = P(name, -0.07, 0.07, -0.20, blade_len + 0.06)
    gw = 0.040 if ornate else 0.034
    noodle(c, [(0, -grip_len * 0.75), (0, grip_len * 0.25)], bgra(grip), gw)
    for u in np.linspace(-grip_len * 0.65, grip_len * 0.18, 6):
        stroke(c, [(-gw * 0.45, u), (gw * 0.45, u + 0.02)], shade_of(bgra(grip), 1.6), 0.004)
    fill_outlined(c, ell(0, -grip_len * 0.78, 0.016, 0.012), bgra("#E2B23C" if ornate else "#8A8A96"), 0.006)
    gz = grip_len * 0.27
    fill_outlined(c, ell(0, gz, 0.05 if ornate else 0.04, 0.014), bgra(guard), 0.008)
    blade = [(-0.014, gz + 0.012), (0.012, gz + 0.012), (0.016, gz + blade_len * 0.8), (0.0, gz + blade_len), (-0.012, gz + blade_len * 0.85)]
    blade = chaikin(blade, 1)
    fill_outlined(c, blade, bgra("#DDE3EE"), 0.010)
    bm = c.mask(blade, -0.004)
    clipped(c, bgra("#AEB8CA"), [(0.0, gz), (0.03, gz), (0.03, gz + blade_len), (0.0, gz + blade_len)], bm)
    clipped_stroke(c, WHITE, [(-0.006, gz + 0.04), (-0.004, gz + blade_len * 0.8)], 0.004, bm)
    c.save(props)

katana("katana_sen", "#6B3FA0", "#E2B23C", 0.86, 0.28, ornate=True)
katana("katana_red", "#B8322B", "#2A2A2A")
katana("katana_ronin", "#3A3A3A", "#2A2A2A", 0.70)

# ---- v7 hero props for close-up inserts, drawn at 2x size (use scale 0.5 in Blender = 4000 px per metre on screen)
def katana_hero(name, grip="#6B3FA0", K=2.0):
    """A real katana, pointing up, pivot at the guard: purple-wrapped grip, gold tsuba and habaki, a blade with a slight
    curve (sori), a shinogi ridge, a wavy hamon and a proper kissaki. The spine (top when tilted right) is the -x side."""
    L, w0, w1 = 0.92 * K, 0.052 * K, 0.042 * K
    OL = 0.0045 * K
    c = P(name, -0.07 * K, 0.07 * K, -0.30 * K, L + 0.03 * K, pivot=(0.0, 0.0))
    us = np.linspace(0, 1, 60)
    cx = lambda u: -0.030 * K * u * u                                   # sori: the tip bends toward the spine
    z0 = 0.045 * K; zk = L - 0.075 * K                                  # habaki top, yokote (start of the point)
    zz = z0 + (zk - z0) * us; ww = w0 + (w1 - w0) * us
    spine = [(cx(u) - wv / 2, z) for u, z, wv in zip(us, zz, ww)]
    edge = [(cx(u) + wv / 2, z) for u, z, wv in zip(us, zz, ww)]
    tip = (cx(1.0) - w1 / 2 + 0.002 * K, L)                             # the point sits on the spine side
    kis = [(edge[-1][0] + (tip[0] - edge[-1][0]) * (1 - math.cos(t * math.pi / 2)) , zk + (L - zk) * math.sin(t * math.pi / 2)) for t in np.linspace(0, 1, 16)[1:]]
    blade = spine[:] + [tip] + list(reversed(edge + kis[:-1]))
    fill_outlined(c, blade, bgra("#9EAAC2"), OL)
    bm = c.mask(blade, -0.003 * K)
    # shinogi-ji: the darker flat strip along the spine, ending in the ko-shinogi line at the yokote
    sj = [(x, z) for x, z in spine] + [(cx(1.0) - w1 * 0.05, zk + 0.01 * K)] + [(cx(u) - wv * 0.12, z) for u, z, wv in reversed(list(zip(us, zz, ww)))]
    clipped(c, bgra("#7F8BA6"), sj, bm)
    # hamon: the lighter tempered zone along the edge with a wavy (notare / gunome) boundary
    rng = np.random.default_rng(3)
    wav = [(cx(u) + wv * (0.12 + 0.13 * math.sin(u * 38) + 0.06 * math.sin(u * 83 + 1.3)), z) for u, z, wv in zip(np.linspace(0, 1, 240), np.linspace(z0, zk, 240), np.linspace(w0, w1, 240))]
    ham = wav + [(edge[-1][0] - 0.004 * K, zk + 0.03 * K)] + [(x + 0.01 * K, z) for x, z in reversed(edge)]
    clipped(c, bgra("#EEF2F8"), ham, bm)
    clipped_stroke(c, bgra("#FFFFFF"), [(x - 0.0035 * K, z) for x, z in edge[2:]] + [(kis[-3][0], kis[-3][1])], 0.0035 * K, bm)
    clipped_stroke(c, bgra("#D7DEEA"), [(cx(u) - wv * 0.12, z) for u, z, wv in zip(us, zz, ww)], 0.0025 * K, bm)   # ridge glint
    outline(c, blade, OL)
    # habaki (gold collar), tsuba (guard, seen edge-on), grip with diamond wrap, gold end cap
    hb = [(-w0 / 2 - 0.004 * K, 0.004 * K), (w0 / 2 + 0.004 * K, 0.004 * K), (w0 / 2 + 0.002 * K, z0), (-w0 / 2 - 0.002 * K, z0)]
    fill_outlined(c, hb, bgra("#E2B23C"), OL)
    clipped_stroke(c, bgra("#F6DC8A"), [(-w0 / 2 + 0.004 * K, 0.010 * K), (-w0 / 2 + 0.004 * K, z0 - 0.006 * K)], 0.004 * K, c.mask(hb, -0.002 * K))
    fill_outlined(c, ell(0, -0.004 * K, 0.060 * K, 0.013 * K), bgra("#C99A2E"), OL)
    gr = chaikin([(-0.019 * K, -0.016 * K), (0.019 * K, -0.016 * K), (0.017 * K, -0.27 * K), (-0.017 * K, -0.27 * K)], 1)
    fill_outlined(c, gr, bgra(grip), OL)
    gm = c.mask(gr, -0.002 * K)
    for z in np.linspace(-0.03 * K, -0.25 * K, 9):
        clipped(c, bgra("#F2ECDD"), [(0, z + 0.009 * K), (0.010 * K, z), (0, z - 0.009 * K), (-0.010 * K, z)], gm)
        clipped_stroke(c, shade_of(bgra(grip), 1.5), [(-0.02 * K, z - 0.012 * K), (0.02 * K, z + 0.012 * K)], 0.003 * K, gm)
    fill_outlined(c, ell(0, -0.272 * K, 0.019 * K, 0.010 * K), bgra("#E2B23C"), OL)
    c.save(props)

katana_hero("katana_hero")

def leaf_hero(name, K=2.0):
    """An autumn leaf for close-ups: almond shape with a pointed tip, midrib and side veins, orange with a warm centre,
    thin outline, short stem. Long axis vertical (stem down), pivot at its centre, 7 cm long."""
    c = P(name, -0.025 * K, 0.025 * K, -0.045 * K, 0.040 * K, pivot=(0.0, 0.0))
    side = [(0.018 * K * math.sin(math.pi * t) ** 0.8 * (1 - 0.25 * t), -0.030 * K + 0.066 * K * t) for t in np.linspace(0, 1, 40)]
    pts = side + [(-x, z) for x, z in reversed(side)]
    fill_outlined(c, pts, bgra("#D23E0E"), 0.0035 * K)
    m = c.mask(pts, -0.0015 * K)
    clipped(c, bgra("#EE7A16"), ell(-0.004 * K, 0.002 * K, 0.009 * K, 0.022 * K), m, alpha=0.75)
    clipped(c, bgra("#C9521F"), [(0.004 * K, -0.03 * K), (0.03 * K, -0.03 * K), (0.03 * K, 0.04 * K), (0.006 * K, 0.04 * K)], m, alpha=0.35)
    clipped_stroke(c, bgra("#A8401A"), [(0, -0.030 * K), (0.0, 0.033 * K)], 0.0022 * K, m)
    for z in np.linspace(-0.020 * K, 0.020 * K, 5):
        for sx in (-1, 1):
            clipped_stroke(c, bgra("#B94A1E"), [(0, z), (sx * 0.013 * K, z + 0.011 * K)], 0.0015 * K, m)
    noodle(c, [(0, -0.030 * K), (0.001 * K, -0.036 * K), (0.003 * K, -0.042 * K)], bgra("#8E3418"), 0.0025 * K, 0.0012 * K)
    c.save(props)

leaf_hero("leaf_hero")

c = P("stomp", -0.40, 0.40, -0.02, 0.36, pivot=(0.0, 0.0))   # a stomp: dust puff low on the ground, chips flying out
for x, z, r in ((-0.22, 0.06, 0.07), (0.23, 0.065, 0.075), (-0.09, 0.10, 0.10), (0.10, 0.11, 0.105), (0.0, 0.06, 0.09), (-0.32, 0.035, 0.04), (0.33, 0.04, 0.045)):
    fill_outlined(c, ell(x, z, r, r * 0.8), bgra("#EFE3CC"), 0.008)
for x, z, r in ((-0.07, 0.13, 0.045), (0.12, 0.14, 0.045)):
    fill(c, ell(x, z, r, r * 0.65), bgra("#FFF8EA"))
for x, z, a in ((-0.30, 0.22, 20), (-0.16, 0.30, -15), (0.20, 0.29, 35), (0.33, 0.20, -30)):
    fill_outlined(c, rot([(x - 0.018, z - 0.012), (x + 0.02, z - 0.008), (x + 0.004, z + 0.016)], x, z, a), bgra("#8A6A4E"), 0.006)
c.save(props)

c = P("bowl", -0.09, 0.09, -0.06, 0.07)          # black tea bowl seen a little from above, green tea
fill_outlined(c, chaikin([(-0.075, 0.03), (0.075, 0.03), (0.06, -0.03), (0.03, -0.05), (-0.03, -0.05), (-0.06, -0.03)], 2), bgra("#2A2630"), 0.012)
fill_outlined(c, ell(0, 0.03, 0.075, 0.022), bgra("#8DBA4E"), 0.010)
fill(c, ell(-0.02, 0.035, 0.03, 0.008), bgra("#B8DA80"))
stroke(c, [(0.03, -0.01), (0.055, 0.0)], bgra("#5A5466"), 0.006)
c.save(props)

c = P("whisk", -0.05, 0.05, -0.10, 0.12)          # bamboo whisk, handle up, pivot at the grip
noodle(c, [(0, 0.10), (0, -0.01)], bgra("#D9B878"), 0.022)
tines = chaikin([(-0.035, -0.01), (0.035, -0.01), (0.04, -0.06), (0.0, -0.09), (-0.04, -0.06)], 2)
fill_outlined(c, tines, bgra("#E8D3A0"), 0.010)
tm = c.mask(tines, -0.004)
for x in np.linspace(-0.03, 0.03, 7):
    clipped_stroke(c, shade_of(bgra("#E8D3A0"), 0.7), [(x * 0.3, -0.01), (x, -0.085)], 0.003, tm)
c.save(props)

c = P("kettle", -0.16, 0.16, -0.01, 0.30, pivot=(0.0, 0.0))   # iron kettle (tetsubin)
body_ = chaikin([(-0.13, 0.12), (-0.10, 0.20), (0.10, 0.20), (0.13, 0.12), (0.10, 0.02), (-0.10, 0.02)], 3)
stroke(c, ell(0, 0.20, 0.09, 0.09, 0.15, math.pi - 0.15, 30), LINE, 0.016)
fill_outlined(c, [(0.10, 0.12), (0.16, 0.17), (0.17, 0.155), (0.12, 0.09)], bgra("#3A3640"), 0.008)
fill_outlined(c, body_, bgra("#3A3640"))
bm_ = c.mask(body_, -0.006)
for x in np.linspace(-0.09, 0.09, 6):
    for z in np.linspace(0.05, 0.17, 4):
        clipped(c, bgra("#4C4854"), ell(x, z, 0.008, 0.008), bm_)
fill_outlined(c, ell(0, 0.205, 0.05, 0.012), bgra("#2A2630"), 0.008)
c.save(props)

c = P("stick", -0.04, 0.04, -0.90, 0.20)        # walking stick, grip at the pivot
noodle(c, [(0, 0.15), (0.005, -0.88)], bgra("#7A5634"), 0.025)
fill_outlined(c, ell(0, 0.16, 0.03, 0.03), bgra("#5A3E26"), 0.008)
c.save(props)

c = P("bundle", -0.15, 0.15, -0.20, 0.10)       # furoshiki bundle, knot at the pivot
bd = chaikin([(-0.13, -0.05), (-0.11, -0.17), (0.11, -0.17), (0.13, -0.05), (0.06, -0.01), (-0.06, -0.01)], 3)
fill_outlined(c, bd, bgra("#3E6AA0"))
bdm = c.mask(bd, -0.006)
for x in np.linspace(-0.12, 0.12, 6):
    for z in np.linspace(-0.16, -0.03, 4):
        clipped(c, bgra("#F4F1E8"), ell(x + (0.02 if int(z * 100) % 2 else 0), z, 0.008, 0.008), bdm)
fill_outlined(c, [(-0.04, 0.0), (0.0, 0.06), (0.04, 0.0), (0.0, -0.03)], bgra("#3E6AA0"), 0.010)
c.save(props)

c = P("maple", -0.06, 0.06, -0.07, 0.06)        # maple leaf
pts = []
for k in range(5):
    a = math.radians(90 + (k - 2) * 50)
    for r, da in ((0.055, 0), (0.025, 25)):
        pts.append((r * math.cos(a + math.radians(da)), r * math.sin(a + math.radians(da))))
fill_outlined(c, pts, bgra("#D9472B"), 0.008)
for k in range(5):
    a = math.radians(90 + (k - 2) * 50)
    stroke(c, [(0, -0.005), (0.04 * math.cos(a), 0.04 * math.sin(a))], bgra("#9E2A1A"), 0.003)
stroke(c, [(0, -0.005), (0.004, -0.06)], bgra("#9E2A1A"), 0.005)
c.save(props)

c = P("stain", -0.12, 0.12, -0.10, 0.10)        # wet tea stain on the samurai's chest
st = chaikin([(-0.09, 0.03), (-0.05, 0.08), (0.02, 0.07), (0.09, 0.05), (0.08, -0.02), (0.10, -0.07), (0.03, -0.05), (-0.04, -0.08), (-0.08, -0.04)], 3)
fill(c, st, bgra("#6E9A3A", 230))
for x, z in ((0.04, -0.09), (-0.06, -0.095)):
    fill(c, ell(x, z, 0.008, 0.012), bgra("#6E9A3A", 230))
c.save(props)

c = P("splash", -0.05, 1.05, -0.30, 0.40, pivot=(0.0, 0.0))   # matcha flying out of the bowl, toward screen right
MATCHA, MATCHA_HI = bgra("#8DBA4E"), bgra("#C6E38A")
top = [(0.0, 0.02), (0.15, 0.16), (0.35, 0.24), (0.55, 0.24), (0.75, 0.17), (0.95, 0.05)]
bot = [(0.95, 0.0), (0.78, 0.08), (0.56, 0.13), (0.36, 0.12), (0.17, 0.05), (0.02, -0.04)]
ribbon = chaikin(top + bot, 2)
fill_outlined(c, ribbon, MATCHA, 0.016)
rm = c.mask(ribbon, -0.01)
clipped_stroke(c, MATCHA_HI, [(0.12, 0.11), (0.35, 0.19), (0.58, 0.19)], 0.018, rm)
for (x, z, r) in ((0.30, 0.31, 0.03), (0.48, 0.34, 0.022), (0.66, 0.29, 0.028), (0.86, 0.17, 0.024), (1.0, -0.06, 0.03),
                  (0.88, -0.14, 0.02), (0.62, 0.02, 0.018), (0.20, -0.10, 0.022), (0.97, 0.12, 0.016)):
    d_ = chaikin([(x, z + r * 1.5), (x + r, z), (x, z - r), (x - r, z)], 2)
    fill_outlined(c, d_, MATCHA, 0.010)
    fill(c, ell(x - r * 0.3, z + r * 0.2, r * 0.3, r * 0.3), MATCHA_HI)
c.save(props)

c = P("steam", -0.16, 0.16, 0.0, 0.55, pivot=(0.0, 0.0))     # cartoon steam: three wavy white wisps
for k, x0_ in enumerate((-0.08, 0.0, 0.08)):
    pts = [(x0_ + 0.03 * math.sin(z * 22 + k), z) for z in np.linspace(0.04 + k * 0.03, 0.42 + (k % 2) * 0.08, 30)]
    stroke(c, pts, bgra("#7A7A96", 200), 0.030)
    stroke(c, pts, WHITE, 0.020)
c.save(props)

c = P("bubble", -0.55, 0.55, -0.45, 0.45)       # thought bubble
cl = []
for k in range(11):
    a = 2 * math.pi * k / 11
    cl += ell(0.40 * math.cos(a), 0.30 * math.sin(a), 0.14, 0.12, a - 1.4, a + 1.4, 12)
cl = chaikin(cl, 1)
fill_outlined(c, cl, WHITE)
for (x, z, r) in ((-0.30, -0.35, 0.05), (-0.40, -0.42, 0.03)):
    fill_outlined(c, ell(x, z, r, r), WHITE, 0.010)
c.save(props)

c = P("scroll", -0.30, 0.30, -0.85, 0.05)       # hanging scroll for the tea room
fill_outlined(c, [(-0.26, 0.0), (0.26, 0.0), (0.26, -0.80), (-0.26, -0.80)], bgra("#7A8A6A"))
fill_outlined(c, [(-0.20, -0.06), (0.20, -0.06), (0.20, -0.72), (-0.20, -0.72)], bgra("#F2EAD6"), 0.010)
for (x0_, z0_, x1_, z1_) in ((0.02, -0.15, -0.04, -0.40), (-0.06, -0.30, 0.08, -0.28), (0.05, -0.42, -0.03, -0.62), (-0.08, -0.55, 0.06, -0.58)):
    stroke(c, [(x0_, z0_), (x1_, z1_)], LINE, 0.018)
fill(c, ell(0.10, -0.66, 0.02, 0.02), bgra("#C8402F"))
for z in (0.0, -0.80):
    noodle(c, [(-0.29, z), (0.29, z)], bgra("#5A3E26"), 0.022)
c.save(props)

with open(os.path.join(PR, "parts.json"), "w") as fh:
    json.dump(dict(ppm=PPM, parts=props), fh, indent=1)
print("wrote", len(props), "props")
