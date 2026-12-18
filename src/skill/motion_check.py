"""Jerk checker for rendered frames (idea from Mr. Quad's kit, tools/motion_check.py; written fresh for our f_NNNN.jpg).

usage: python src/skill/motion_check.py <frames dir> [--fps 30] [--start N] [--end N]

For each pair of frames it measures the camera move on a small grey copy (DIS optical flow, long side 480 px,
the caption band masked): pan (median flow) and push (median radial flow), both in frame-widths per second.
Cuts (a big jump between two frames) split the clip into shots; each shot is checked on its own:
  JERK        the speed changes faster than 4x the shot's usual change and by more than 0.35 fw/s in one frame
  HARD-STOP   moving > 0.25 fw/s, then under 0.03 fw/s within 2 frames (a move that slams to a halt)
  HARD-START  the same backwards
  DEAD-STILL  0.2 s or more where nothing in the picture moves at all
Prints one line per problem and PASS / FIX. Works on stills of a frame range too, so no preview video is needed.
"""
import argparse, glob, os, re
import cv2
import numpy as np

def load(p, w=270):
    im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
    h = int(im.shape[0] * w / im.shape[1])
    return cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames"); ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--start", type=int, default=0); ap.add_argument("--end", type=int, default=10 ** 9)
    a = ap.parse_args()
    fs = [(int(re.findall(r"(\d+)", os.path.basename(p))[-1]), p) for p in glob.glob(os.path.join(a.frames, "f_*.jpg"))]
    fs = sorted(x for x in fs if a.start <= x[0] <= a.end)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    prev = load(fs[0][1]); H, W = prev.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rx, ry = xx - W / 2, yy - H / 2; rn = np.sqrt(rx ** 2 + ry ** 2) + 1e-3
    keep = np.ones((H, W), bool); keep[int(H * 0.62):int(H * 0.78)] = False      # caption band
    rows = []
    for n, p in fs[1:]:
        cur = load(p)
        diff = np.abs(cur.astype(np.int16) - prev.astype(np.int16)).mean()
        fl = dis.calc(prev, cur, None)
        u, v = fl[..., 0][keep], fl[..., 1][keep]
        pan = np.hypot(np.median(u), np.median(v)) / W * a.fps
        push = abs(np.median(((fl[..., 0] * rx + fl[..., 1] * ry) / rn)[keep])) / W * a.fps
        alive = np.percentile(np.hypot(u, v), 90) / W * a.fps
        rows.append(dict(f=n, spd=pan + push, alive=alive, diff=diff))
        prev = cur
    cut_at = np.median([r["diff"] for r in rows]) * 6 + 8
    shots, curs = [], []
    for r in rows:
        if r["diff"] > cut_at and curs:
            shots.append(curs); curs = []
            continue
        curs.append(r)
    if curs:
        shots.append(curs)
    probs = []
    for sh in shots:
        s = np.array([r["spd"] for r in sh]); fr = [r["f"] for r in sh]
        if len(s) < 5:
            continue
        acc = np.abs(np.diff(s))
        base = np.median(acc) + 1e-3
        for i, x in enumerate(acc):
            if x > 4 * base and x > 0.35:
                probs.append((fr[i + 1], f"JERK speed {s[i]:.2f} -> {s[i + 1]:.2f} fw/s"))
        for i in range(len(s) - 2):
            if s[i] > 0.25 and min(s[i + 1:i + 3]) < 0.03:
                probs.append((fr[i + 1], f"HARD-STOP {s[i]:.2f} fw/s to {min(s[i + 1:i + 3]):.2f}"))
            if s[i + 2] > 0.25 and max(s[i:i + 2]) < 0.03:
                probs.append((fr[i + 1], f"HARD-START {max(s[i:i + 2]):.2f} to {s[i + 2]:.2f} fw/s"))
        still = 0
        for r in sh:
            still = still + 1 if r["alive"] < 0.004 else 0
            if still == int(0.2 * a.fps):
                probs.append((r["f"], "DEAD-STILL 0.2 s with nothing moving"))
    print(f"motion_check: {len(rows) + 1} frames, {len(shots)} shots (cuts at mean diff > {cut_at:.1f})")
    for f, m in sorted(probs):
        print(f"  f{f:04d}  t={(f - 1) / a.fps:6.2f}s  {m}")
    print("PASS" if not probs else f"FIX ({len(probs)} problem(s))")
    return 0 if not probs else 1

if __name__ == "__main__":
    raise SystemExit(main())
