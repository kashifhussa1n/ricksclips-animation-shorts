"""Load a downloaded glTF/GLB model into the scene (kit idea: kit/model.js loadModel).

place_model(path, height=..., turn=..., at=(x, y, z)) imports it once under an empty, scales it so its height is
`height` metres (a character is about 1.8 m), stands it on the floor at `at`, turns it `turn` degrees about the vertical,
and makes it take our sun, shadows and reflections. Log its credit first: python src/model_info.py <file> --log "...".
"""
import bpy, math
from mathutils import Vector

def place_model(path, height=None, scale=None, turn=0.0, at=(0, 0, 0), name=None):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(name or "Model", None); bpy.context.scene.collection.objects.link(root)
    for o in new:
        if o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    s = scale if scale is not None else (height / max(1e-6, hi.z - lo.z) if height else 1.0)
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    for o in new:                                       # recentre: feet on the floor, middle on the root
        if o.parent is root:
            o.location -= centre
    root.scale = (s, s, s); root.rotation_euler.z = math.radians(turn); root.location = at
    for o in new:
        if o.type == "MESH":
            o.visible_shadow = True
    print(f"MODEL {path}: {len(new)} objects, {hi.z - lo.z:.2f} m tall -> x{s:.3f}", flush=True)
    return root
