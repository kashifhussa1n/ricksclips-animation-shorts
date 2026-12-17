"""Draw a placeholder 2D cut-out character as separate PNG parts (head, faces, body, arms, extras).

Every part is drawn in character metres (x right, z up, feet at z=0) and saved with its rectangle,
so the Blender script can place each part as a textured card at the right spot.
Run:  python draw_character.py <out_dir>
"""
import json, math, os, sys
import cv2
import numpy as np

OUT = sys.argv[1] if len(sys.argv) > 1 else "assets/char"
os.makedirs(OUT, exist_ok=True)

PPM = 2000          # final pixels per metre
SS = 2              # supersampling
S = PPM * SS
LINE = (14, 12, 22, 255)          # near-black warm (BGRA)
OUTLINE = 0.024                   # metres, full stroke width (half shows outside a fill); 0.024 = bold ink like the references (~5 % of head width)

def bgra(hexs, a=255):
    hexs = hexs.lstrip("#"); r, g, b = (int(hexs[i:i + 2], 16) for i in (0, 2, 4))
    return (b, g, r, a)

SKIN, SHADE = bgra("#FCF9F4"), bgra("#E4D3DE")
COAT, COAT_DK, BELT = bgra("#2E7E88"), bgra("#215E66"), bgra("#E0A43C")
TROUSER, HAIR, MOUTH, TONGUE = bgra("#3B3550"), bgra("#4A2E22"), bgra("#7A1F22"), bgra("#F08A8A")
WHITE, SWEAT = bgra("#FFFFFF"), bgra("#8ED6F6")

parts = {}

class Canvas:
    def __init__(self, name, x0, x1, z0, z1, pivot=None):
        self.name, self.x0, self.x1, self.z0, self.z1 = name, x0, x1, z0, z1
        self.w, self.h = int(round((x1 - x0) * S)), int(round((z1 - z0) * S))
        self.img = np.zeros((self.h, self.w, 4), np.uint8)
        self.pivot = pivot or ((x0 + x1) / 2, z0)
    def p(self, x, z):
        return (int(round((x - self.x0) * S)), int(round((self.z1 - z) * S)))
    def pts(self, xz):
        return np.array([self.p(x, z) for x, z in xz], np.int32)
    def px(self, m):
        return max(1, int(round(m * S)))
    def save(self):
        small = cv2.resize(self.img, (self.w // SS, self.h // SS), interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(OUT, self.name + ".png"), small)
        parts[self.name] = dict(rect=[self.x0, self.x1, self.z0, self.z1], pivot=list(self.pivot))

def fill_outlined(c, xz, color, outline=OUTLINE):
    pts = c.pts(xz)
    cv2.polylines(c.img, [pts], True, LINE, c.px(outline), cv2.LINE_AA)
    cv2.fillPoly(c.img, [pts], color, cv2.LINE_AA)

def stroke(c, xz, color, width, closed=False):
    pts = c.pts(xz)
    cv2.polylines(c.img, [pts], closed, color, c.px(width), cv2.LINE_AA)
    r = c.px(width) // 2
    for q in (pts[0], pts[-1]):
        cv2.circle(c.img, tuple(int(v) for v in q), r, color, -1, cv2.LINE_AA)

def noodle(c, xz, color, width, outline=OUTLINE * 0.5):
    stroke(c, xz, LINE, width + 2 * outline)
    stroke(c, xz, color, width)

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

def ellipse_pts(cx, cz, a, b, t0=0, t1=2 * math.pi, n=80):
    return [(cx + a * math.cos(t), cz + b * math.sin(t)) for t in np.linspace(t0, t1, n)]

# ---------------- head (no face) ----------------
HC = (0.0, 1.535)            # head centre
HA, HB, TILT = 0.205, 0.215, math.radians(3)

def head_shape(grow=0.0):
    pts = []
    for t in np.linspace(0, 2 * math.pi, 160, endpoint=False):
        x = (HA + grow) * math.cos(t) * (1 + 0.07 * math.sin(t))     # wider crown
        z = (HB + grow) * math.sin(t) * (1 - 0.05 * max(0, -math.sin(t)))  # flatter jaw
        xr = x * math.cos(TILT) - z * math.sin(TILT)
        zr = x * math.sin(TILT) + z * math.cos(TILT)
        pts.append((HC[0] + xr, HC[1] + zr))
    return pts

head = Canvas("head", -0.27, 0.27, 1.27, 1.81, pivot=(0.0, 1.32))
fill_outlined(head, head_shape(), SKIN, OUTLINE * 1.25)
# soft lilac shade on the right (away from a key light on the left/back)
mask = np.zeros(head.img.shape[:2], np.uint8)
cv2.fillPoly(mask, [head.pts(head_shape(-0.006))], 255, cv2.LINE_AA)
xs = (np.arange(head.w) / S + head.x0 - HC[0]) / HA
wgt = np.clip((xs - 0.50) / 0.40, 0, 1)[None, :] * (mask / 255.0)
wgt = cv2.GaussianBlur(wgt.astype(np.float32), (0, 0), head.px(0.012)) * (mask / 255.0)
for ch in range(3):
    head.img[..., ch] = (head.img[..., ch] * (1 - wgt * 0.85) + SHADE[ch] * wgt * 0.85).astype(np.uint8)
# hair cap clipped to the head
hair = np.zeros_like(head.img)
cap = [(HC[0] - 0.24, HC[1] + 0.03)] + [(HC[0] + x, HC[1] + 0.085 + 0.014 * math.sin(x * 30)) for x in np.linspace(-0.22, 0.22, 40)] + [(HC[0] + 0.24, HC[1] + 0.03), (HC[0] + 0.24, HC[1] + 0.3), (HC[0] - 0.24, HC[1] + 0.3)]
cv2.fillPoly(hair, [head.pts(cap)], HAIR, cv2.LINE_AA)
inside = cv2.erode(mask, np.ones((3, 3), np.uint8))
hm = (hair[..., 3:4] / 255.0) * (inside[..., None] / 255.0)
head.img[..., :3] = (head.img[..., :3] * (1 - hm) + hair[..., :3] * hm).astype(np.uint8)
edge = [(HC[0] + x, HC[1] + 0.085 + 0.014 * math.sin(x * 30)) for x in np.linspace(-0.19, 0.19, 40)]
stroke(head, edge, LINE, 0.007)
# a little tuft on top
tuft = chaikin([(-0.03, 1.745), (0.0, 1.80), (0.05, 1.79), (0.03, 1.74)], 3)
fill_outlined(head, tuft, HAIR, OUTLINE)
cv2.polylines(head.img, [head.pts(head_shape())], True, LINE, head.px(OUTLINE * 1.25), cv2.LINE_AA)
head.save()

# ---------------- faces (same rectangle as the head) ----------------
EY, BRZ, MZ = 1.505, 1.585, 1.405
EX = 0.078

def brow(c, cx, cz, w, ang_deg, th=0.016, arch=0.006):
    a = math.radians(ang_deg); pts_top, pts_bot = [], []
    for t in np.linspace(-1, 1, 30):
        x = cx + t * w / 2; zc = cz + arch * (1 - t * t)
        half = th / 2 * (1 - t * t) ** 0.6 + 0.0015
        pts_top.append((x, zc + half)); pts_bot.append((x, zc - half))
    poly = pts_top + pts_bot[::-1]
    rot = [(cx + (x - cx) * math.cos(a) - (z - cz) * math.sin(a), cz + (x - cx) * math.sin(a) + (z - cz) * math.cos(a)) for x, z in poly]
    cv2.fillPoly(c.img, [c.pts(rot)], LINE, cv2.LINE_AA)

def leaf_mouth(c, cx, cz, w, h, tilt=0.0):
    top = [(cx + t * w / 2, cz + h * 0.25 * (1 - t * t) + tilt * t * w) for t in np.linspace(-1, 1, 30)]
    bot = [(cx + t * w / 2, cz - h * 0.75 * (1 - t * t) + tilt * t * w) for t in np.linspace(1, -1, 30)]
    cv2.fillPoly(c.img, [c.pts(top + bot)], LINE, cv2.LINE_AA)

def face(name, draw):
    c = Canvas(name, head.x0, head.x1, head.z0, head.z1, pivot=head.pivot)
    draw(c); c.save()

def f_neutral(c):
    for s in (-1, 1):
        brow(c, s * EX, BRZ, 0.085, -s * 4)
        cv2.ellipse(c.img, c.p(s * EX, EY + 0.012), (c.px(0.028), c.px(0.03)), 0, 0, 180, LINE, -1, cv2.LINE_AA)
    leaf_mouth(c, 0.0, MZ, 0.055, 0.02)

def f_blink(c):
    for s in (-1, 1):
        brow(c, s * EX, BRZ - 0.006, 0.085, -s * 4)
        stroke(c, [(s * EX - 0.027, EY + 0.004), (s * EX + 0.027, EY + 0.004)], LINE, 0.009)
    leaf_mouth(c, 0.0, MZ, 0.055, 0.02)

def f_shock(c):
    for s in (-1, 1):
        brow(c, s * EX, BRZ + 0.045, 0.08, s * 8, arch=0.012)
        cv2.circle(c.img, c.p(s * EX, EY), c.px(0.040), WHITE, -1, cv2.LINE_AA)
        cv2.circle(c.img, c.p(s * EX, EY), c.px(0.040), LINE, c.px(0.008), cv2.LINE_AA)
        cv2.circle(c.img, c.p(s * EX, EY), c.px(0.011), LINE, -1, cv2.LINE_AA)
    cv2.ellipse(c.img, c.p(0, MZ - 0.005), (c.px(0.020), c.px(0.028)), 0, 0, 360, LINE, -1, cv2.LINE_AA)
    cv2.ellipse(c.img, c.p(0, MZ - 0.005), (c.px(0.013), c.px(0.021)), 0, 0, 360, MOUTH, -1, cv2.LINE_AA)

def f_nervous(c):
    for s in (-1, 1):
        brow(c, s * EX, BRZ + 0.02, 0.08, s * 14)
        cv2.ellipse(c.img, c.p(s * EX, EY), (c.px(0.014), c.px(0.022)), 0, 0, 360, LINE, -1, cv2.LINE_AA)
    w, h = 0.13, 0.05
    box = chaikin([(-w / 2, MZ + h / 2), (w / 2, MZ + h / 2), (w / 2 * 0.85, MZ - h / 2), (-w / 2 * 0.85, MZ - h / 2)], 2)
    fill_outlined(c, box, WHITE, 0.012)
    for x in np.linspace(-w / 2 + w / 5, w / 2 - w / 5, 4):
        stroke(c, [(x, MZ + h / 2 - 0.004), (x, MZ - h / 2 + 0.004)], LINE, 0.005)
    stroke(c, [(-w / 2 + 0.008, MZ), (w / 2 - 0.008, MZ)], LINE, 0.005)

def f_happy(c):
    for s in (-1, 1):
        brow(c, s * EX, BRZ + 0.02, 0.08, -s * 2, arch=0.01)
        arc = ellipse_pts(s * EX, EY - 0.012, 0.03, 0.028, 0.15, math.pi - 0.15, 30)
        stroke(c, arc, LINE, 0.011)
    w = 0.11
    mouth = [(x, MZ + 0.018) for x in np.linspace(-w / 2, w / 2, 20)] + ellipse_pts(0, MZ + 0.018, w / 2, 0.06, 0, -math.pi, 40)[1:]
    fill_outlined(c, mouth, MOUTH, 0.012)
    tongue = ellipse_pts(0.005, MZ - 0.022, 0.032, 0.016, 0, 2 * math.pi, 40)
    m2 = np.zeros(c.img.shape[:2], np.uint8); cv2.fillPoly(m2, [c.pts(mouth)], 255)
    t2 = np.zeros_like(c.img); cv2.fillPoly(t2, [c.pts(tongue)], TONGUE, cv2.LINE_AA)
    tm = (t2[..., 3:4] / 255.0) * (cv2.erode(m2, np.ones((c.px(0.01),) * 2, np.uint8))[..., None] / 255.0)
    c.img[..., :3] = (c.img[..., :3] * (1 - tm) + t2[..., :3] * tm).astype(np.uint8)

for nm, fn in [("face_neutral", f_neutral), ("face_blink", f_blink), ("face_shock", f_shock),
               ("face_nervous", f_nervous), ("face_happy", f_happy)]:
    face(nm, fn)

# ---------------- body: coat + legs + shoes ----------------
body = Canvas("body", -0.28, 0.28, -0.02, 1.36, pivot=(0.0, 0.0))
for s in (-1, 1):
    leg = [(s * (0.065 + 0.008 * math.sin(t * math.pi * 1.5)), 0.66 - t * 0.6) for t in np.linspace(0, 1, 30)]
    noodle(body, leg, TROUSER, 0.042)
    shoe = ellipse_pts(s * 0.088, 0.04, 0.055, 0.032)
    fill_outlined(body, shoe, LINE, 0.006)
coat = chaikin([(-0.12, 1.33), (0.12, 1.33), (0.155, 1.22), (0.20, 0.64), (0.17, 0.60), (-0.17, 0.60), (-0.20, 0.64), (-0.155, 1.22)], 3)
fill_outlined(body, coat, COAT, OUTLINE)
cm = np.zeros(body.img.shape[:2], np.uint8); cv2.fillPoly(cm, [body.pts(coat)], 255)
cm = cv2.erode(cm, np.ones((body.px(0.006),) * 2, np.uint8))
def clipped(color, poly):
    t = np.zeros_like(body.img); cv2.fillPoly(t, [body.pts(poly)], color, cv2.LINE_AA)
    m = (t[..., 3:4] / 255.0) * (cm[..., None] / 255.0)
    body.img[..., :3] = (body.img[..., :3] * (1 - m) + t[..., :3] * m).astype(np.uint8)
clipped(COAT_DK, [(0.06, 1.4), (0.3, 1.4), (0.3, 0.5), (0.09, 0.5)])           # baked side shade
clipped(BELT, [(-0.3, 0.92), (0.3, 0.92), (0.3, 0.875), (-0.3, 0.875)])         # belt
clipped(BELT, [(-0.3, 0.665), (0.3, 0.665), (0.3, 0.64), (-0.3, 0.64)])         # hem band
for zz in (0.92, 0.875, 0.665, 0.64):
    clipped(LINE, [(-0.3, zz + 0.0025), (0.3, zz + 0.0025), (0.3, zz - 0.0025), (-0.3, zz - 0.0025)])
stroke(body, [(-0.06, 1.33), (0.0, 1.22), (0.06, 1.33)], LINE, 0.008)            # collar V
stroke(body, [(0.0, 1.22), (0.0, 0.62)], LINE, 0.006)                            # front seam
for z in (1.12, 1.02, 0.78):
    cv2.circle(body.img, body.p(0.025, z), body.px(0.011), BELT, -1, cv2.LINE_AA)
    cv2.circle(body.img, body.p(0.025, z), body.px(0.011), LINE, body.px(0.004), cv2.LINE_AA)
cv2.polylines(body.img, [body.pts(coat)], True, LINE, body.px(OUTLINE), cv2.LINE_AA)
body.save()

# ---------------- arms (pivot at the shoulder, hanging down) ----------------
for side, nm in ((-1, "arm_L"), (1, "arm_R")):
    a = Canvas(nm, -0.11, 0.11, -0.54, 0.03, pivot=(0.0, 0.0))
    pts = [(side * (0.045 * math.sin(math.pi * t) + 0.015 * t), -0.43 * t) for t in np.linspace(0, 1, 40)]
    noodle(a, pts, LINE, 0.018, 0.0)
    fill_outlined(a, ellipse_pts(pts[-1][0], pts[-1][1] - 0.025, 0.036, 0.04), WHITE, 0.012)
    a.save()

# ---------------- emotion extras ----------------
sw = Canvas("sweat", -0.05, 0.05, -0.07, 0.07, pivot=(0.0, 0.0))
drop = [(0.0, 0.06)] + ellipse_pts(0.0, -0.02, 0.035, 0.04, math.radians(20), math.radians(-200), 50) + [(0.0, 0.06)]
fill_outlined(sw, chaikin(drop, 2), SWEAT, 0.009)
cv2.ellipse(sw.img, sw.p(-0.012, -0.022), (sw.px(0.007), sw.px(0.013)), -20, 0, 360, WHITE, -1, cv2.LINE_AA)
sw.save()

sl = Canvas("shock_lines", -0.42, 0.42, 1.18, 1.98, pivot=(0.0, 1.535))
for ang in (25, 45, 65, 115, 135, 155):
    t = math.radians(ang)
    stroke(sl, [(0.27 * math.cos(t), 1.535 + 0.29 * math.sin(t)), (0.36 * math.cos(t), 1.535 + 0.39 * math.sin(t))], LINE, 0.012)
sl.save()

with open(os.path.join(OUT, "parts.json"), "w") as fh:
    json.dump(dict(ppm=PPM, parts=parts), fh, indent=1)
print("wrote", len(parts), "parts to", OUT)
