"""Shot checker (kit idea: film().audit()). Run inside Blender after the scene is built.

For sampled frames it checks the character as the camera sees it:
  head-cut     the head (with a hat's margin) runs off the frame edge
  in-band      the face sits in the caption band (64-77 % down the frame)
  hidden       something stands between the lens and the face
  body-hidden  something stands between the lens and the chest
  no-person    the character is outside the frame
  ui-zone      the face sits under the YouTube Shorts buttons (right) or title (bottom), or hugs the left edge
Writes <out>/audit.txt and prints a summary line.
"""
import os
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

BAND = (0.64, 0.77)
UI_RIGHT = (0.80, 0.40, 0.92)   # face centre right of 80 % across, between 40 and 92 % down: under the Shorts buttons
UI_BOTTOM = 0.80                # face centre below 80 % down: under the title / channel name
UI_LEFT = 0.10

def _seen(sc, dg, cam_pos, p, ignore):
    d = p - cam_pos; L = d.length; d.normalize(); o = cam_pos.copy()
    for _ in range(6):
        ok, loc, nrm, idx, ob, mtx = sc.ray_cast(dg, o, d, distance=L - 0.05)
        if not ok:
            return True
        if ob.name in ignore or not ob.visible_camera or ob.type != "MESH":
            L -= (loc - o).length; o = loc + d * 0.01; continue
        return ob.name
    return True

def run(sc, cam, root, F, times, out_dir, ignore_objs, head_z=1.535, head_r=0.27, chest_z=1.0):
    ignore = {o.name for o in ignore_objs}
    lines, faults = [], 0
    for t in times:
        sc.frame_set(int(round(F(t))))
        dg = sc.view_layers[0].depsgraph if hasattr(sc.view_layers[0], "depsgraph") else None
        import bpy
        dg = bpy.context.evaluated_depsgraph_get()
        M = root.matrix_world
        cp = cam.matrix_world.translation.copy()
        head = M @ Vector((0, 0, head_z)); chest = M @ Vector((0, 0, chest_z))
        pts = {"l": M @ Vector((-head_r, 0, head_z)), "r": M @ Vector((head_r, 0, head_z)),
               "top": M @ Vector((0, 0, head_z + head_r + 0.08)), "c": head}
        v = {k: world_to_camera_view(sc, cam, p) for k, p in pts.items()}
        found = []
        if not (0 <= v["c"].x <= 1 and 0 <= v["c"].y <= 1) or v["c"].z <= 0:
            found.append("no-person")
        else:
            if min(v["l"].x, v["r"].x) < 0.02 or max(v["l"].x, v["r"].x) > 0.98 or v["top"].y > 0.98:
                found.append("head-cut")
            down = 1 - v["c"].y
            if BAND[0] <= down <= BAND[1]:
                found.append("in-band")
            # Shorts UI: like/comment/share column on the right (about 45-90 % down), title + channel at the bottom
            if v["c"].x > UI_RIGHT[0] and UI_RIGHT[1] <= down <= UI_RIGHT[2] or down > UI_BOTTOM or v["c"].x < UI_LEFT:
                found.append("ui-zone")
            s = _seen(sc, dg, cp, head, ignore)
            if s is not True:
                found.append(f"hidden(by {s})")
            s = _seen(sc, dg, cp, chest, ignore)
            if s is not True:
                found.append(f"body-hidden(by {s})")
        faults += len(found)
        size = abs(v["top"].y - v["c"].y) * 2 if v["c"].z > 0 else 0
        lines.append(f"t={t:5.2f}s  head {100*(1-v['c'].y):4.1f}% down, size {100*size:4.1f}% of frame  " + (", ".join(found) or "ok"))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "audit.txt"), "w") as f:
        f.write("\n".join(lines) + f"\n{faults} fault(s)\n")
    print(f"AUDIT {len(times)} frames, {faults} fault(s) -> {os.path.join(out_dir, 'audit.txt')}", flush=True)
    for ln in lines:
        if not ln.endswith("ok"):
            print("AUDIT", ln, flush=True)
    return faults
