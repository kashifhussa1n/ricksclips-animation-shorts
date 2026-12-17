"""Bake a 'dome' normal map for every character part from its alpha (idea from the 3d-cutout-shorts kit, LIGHT.md).

Each part is treated as a soft pillow: height rises from its outline along a quarter circle of DOME_M metres, is
smoothed so the distance field's creases vanish, then turned into a tangent-space normal map (+x right, +y up,
OpenGL convention, which Blender's Normal Map node expects). Lit in Blender, the side toward the sun reads warm and
the far side falls into a cool shade across the part's whole width.

usage: python make_normals.py <char_dir>      (writes <part>_n.png next to each part)
"""
import json, os, sys
import cv2
import numpy as np

DOME_M = 0.27      # dome radius in metres (kit: 160 px on a 1.75 m / 1024 px card)
BLUR_M = 0.025     # box-blur radius in metres (kit: 7 px = 0.012 m; softer here so the coat ridge does not crease), three passes
STRENGTH = 1.0
SKIP = {"sweat", "shock_lines"}          # effects stay flat
SHARE = ("face_",)                       # faces use the head's dome

def bake(path_in, path_out, ppm):
    im = cv2.imread(path_in, cv2.IMREAD_UNCHANGED)
    a = im[:, :, 3]
    inside = (a > 127).astype(np.uint8)
    d = cv2.distanceTransform(np.pad(inside, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
    r = DOME_M * ppm
    t = np.minimum(d, r) / r
    h = np.sqrt(1 - (1 - t) ** 2) * r
    k = max(1, int(round(BLUR_M * ppm))) * 2 + 1
    for _ in range(3):
        h = cv2.blur(h, (k, k), borderType=cv2.BORDER_REPLICATE)
    h[inside == 0] = 0
    hx = np.zeros_like(h); hy = np.zeros_like(h)
    hx[:, 1:-1] = h[:, 2:] - h[:, :-2]
    hy[1:-1, :] = h[2:, :] - h[:-2, :]            # image rows go down
    nx = -hx * 0.5 * STRENGTH; ny = hy * 0.5 * STRENGTH; nz = np.ones_like(h)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.dstack([nx / l, ny / l, nz / l]) * 0.5 + 0.5
    n[inside == 0] = (0.5, 0.5, 1.0)
    out = (n[:, :, ::-1] * 255 + 0.5).astype(np.uint8)          # RGB -> BGR for OpenCV
    cv2.imwrite(path_out, out)

def main(char_dir):
    meta = json.load(open(os.path.join(char_dir, "parts.json")))
    ppm = meta["ppm"]
    for name in meta["parts"]:
        if name in SKIP or name.startswith(SHARE):
            continue
        bake(os.path.join(char_dir, name + ".png"), os.path.join(char_dir, name + "_n.png"), ppm)
        print("normal", name)

if __name__ == "__main__":
    main(sys.argv[1])
