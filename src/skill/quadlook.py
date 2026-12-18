"""Mr. Quad's look for our engine (2026-12-18; from his kit: references/world.md, sets.render_settings / sky / props_lib.tex_mat).

- cycles(sc, samples): Cycles GPU (OptiX), OIDN, fixed seed, adaptive off (flicker lock), AgX Medium High Contrast.
- hdri_world(sc, places, key): Poly Haven puresky HDRIs, one per place, switched per shot by keyed mix factors.
  The camera sees the sky saturated and graded; the lighting sees it clamped (its sun hotspot never casts a 2nd shadow).
- retexture(mat, tex_dir, ...): the Poly Haven texture only gives LUMINANCE detail; the colour stays the one we chose
  (our palette, our procedural grime), so any texture can be any colour. Box projection on object coordinates, bump from
  the Displacement map, roughness detail from the Rough map.
"""
import os
import bpy
import numpy as np

PH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "polyhaven")


def cycles(sc, samples=16):
    sc.render.engine = "CYCLES"
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type = "OPTIX"; pr.get_devices()
        for d in pr.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception as e:
        print("gpu", e)
    c = sc.cycles
    c.samples = samples; c.seed = 0; c.use_animated_seed = False
    c.use_adaptive_sampling = False                     # flicker lock: every pixel the same sample count
    c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"
    try:
        c.denoising_prefilter = "ACCURATE"; c.denoising_quality = "HIGH"
    except Exception:
        pass
    try:
        c.denoising_use_gpu = True
    except Exception:
        pass
    c.max_bounces = 8; c.diffuse_bounces = 3; c.glossy_bounces = 3; c.transmission_bounces = 8
    c.volume_bounces = 1; c.transparent_max_bounces = 32
    c.sample_clamp_indirect = 8.0; c.caustics_reflective = False; c.caustics_refractive = False
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass


def hexc(h):
    h = h.lstrip("#"); return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


def hdri_world(sc, places):
    """places: {name: dict(hdri=id, rot=deg, sat=1.3, cam=1.0, light=0.85, grad=(hor, mid, top) or None, tint=hex or None)}.
    Returns {name: value node} whose output (0/1) selects the place; key them with set_place()."""
    w = bpy.data.worlds.new("QuadSky"); sc.world = w; w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links; N.clear()
    out = N.new("ShaderNodeOutputWorld"); lp = N.new("ShaderNodeLightPath")
    cam_acc = light_acc = None; sel = {}
    tc = N.new("ShaderNodeTexCoord"); sepz = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sepz.inputs[0])
    for name, P in places.items():
        mp = N.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, np.radians(P.get("rot", 0)))
        L.new(tc.outputs["Generated"], mp.inputs["Vector"])
        env = N.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(os.path.join(PH, "dl_hdri", f"{P['hdri']}_4k.hdr"), check_existing=True)
        L.new(mp.outputs[0], env.inputs["Vector"])
        col = env.outputs["Color"]
        if P.get("tint"):
            t = N.new("ShaderNodeMix"); t.data_type = "RGBA"; t.blend_type = "MULTIPLY"; t.inputs["Factor"].default_value = 1
            L.new(col, t.inputs["A"]); t.inputs["B"].default_value = (*hexc(P["tint"]), 1); col = t.outputs["Result"]
        # lighting branch: clamped so the HDRI's own sun never casts a second shadow; tinted toward our warm light
        cl = N.new("ShaderNodeVectorMath"); cl.operation = "MINIMUM"; cl.inputs[1].default_value = (3, 3, 3); L.new(col, cl.inputs[0])
        lt = N.new("ShaderNodeMix"); lt.data_type = "RGBA"; lt.blend_type = "MULTIPLY"; lt.inputs["Factor"].default_value = 1
        L.new(cl.outputs[0], lt.inputs["A"]); lt.inputs["B"].default_value = (*hexc(P.get("light_tint", "#FFFFFF")), 1)
        bl = N.new("ShaderNodeBackground"); bl.inputs["Strength"].default_value = P.get("light", 0.85); L.new(lt.outputs["Result"], bl.inputs["Color"])
        # camera branch: saturated, with a painted vertical gradient multiplied in (warm horizon carried up)
        hs = N.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = P.get("sat", 1.3); L.new(col, hs.inputs["Color"])
        ccol = hs.outputs["Color"]
        if P.get("grad"):
            rp = N.new("ShaderNodeValToRGB"); cr = rp.color_ramp; g = P["grad"]
            cr.elements[0].position, cr.elements[0].color = 0.5, (*hexc(g[0]), 1)
            cr.elements[1].position, cr.elements[1].color = 0.75, (*hexc(g[2]), 1)
            e = cr.elements.new(0.53); e.color = (*hexc(g[1]), 1)
            L.new(sepz.outputs["Z"], rp.inputs[0])
            gm = N.new("ShaderNodeMix"); gm.data_type = "RGBA"; gm.blend_type = "MULTIPLY"; gm.inputs["Factor"].default_value = 1
            L.new(ccol, gm.inputs["A"]); L.new(rp.outputs["Color"], gm.inputs["B"]); ccol = gm.outputs["Result"]
        bc = N.new("ShaderNodeBackground"); bc.inputs["Strength"].default_value = P.get("cam", 1.0); L.new(ccol, bc.inputs["Color"])
        mix = N.new("ShaderNodeMixShader"); L.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
        L.new(bl.outputs[0], mix.inputs[1]); L.new(bc.outputs[0], mix.inputs[2])
        v = N.new("ShaderNodeValue"); v.name = "place_" + name; v.outputs[0].default_value = 0.0; sel[name] = v
        if cam_acc is None:
            cam_acc = mix.outputs[0]; prev_v = v
        else:
            m2 = N.new("ShaderNodeMixShader"); L.new(v.outputs[0], m2.inputs[0])
            L.new(cam_acc, m2.inputs[1]); L.new(mix.outputs[0], m2.inputs[2]); cam_acc = m2.outputs[0]
    L.new(cam_acc, out.inputs["Surface"])
    return w, sel


def set_place(w, sel, place, frame):
    """Key the sky of `place` on at `frame` (constant keys: the sky switches on the cut). The first place is the base."""
    names = list(sel)
    for i, (nm, v) in enumerate(sel.items()):
        if i == 0:
            continue
        v.outputs[0].default_value = 1.0 if nm == place else 0.0
        v.outputs[0].keyframe_insert("default_value", frame=frame)
    ad = w.node_tree.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"


_TPL = {}
def ph_model(aid, height, at=(0, 0, 0), turn=0.0, tint=None, name=None):
    """A Poly Haven model (glTF, 1k) at real size: imported once, then linked copies. Feet on z=0, centred.
    tint: hex multiplied into its base colour (re-tint to our palette). Returns the root empty, or None if absent."""
    import math
    from mathutils import Vector
    if aid not in _TPL:
        d = os.path.join(PH, aid)
        g = [f for f in os.listdir(d) if f.endswith(".gltf")] if os.path.isdir(d) else []
        if not g:
            _TPL[aid] = None; return None
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(d, g[0]))
        new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        for o in [o for o in bpy.data.objects if o not in before and o.type != "MESH"]:
            bpy.data.objects.remove(o)
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in new for c in o.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        c = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
        tpl = []
        for o in new:
            mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
            o.location -= c
            for coll in list(o.users_collection):
                coll.objects.unlink(o)
            tpl.append(o)
        if tint:
            for o in tpl:
                for sl in o.material_slots:
                    m = sl.material
                    if m and m.use_nodes:
                        b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                        if b is not None:
                            N, L = m.node_tree.nodes, m.node_tree.links
                            mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1
                            bc = b.inputs["Base Color"]
                            if bc.is_linked:
                                L.new(bc.links[0].from_socket, mul.inputs["A"])
                            else:
                                mul.inputs["A"].default_value = bc.default_value
                            mul.inputs["B"].default_value = (*hexc(tint), 1); L.new(mul.outputs["Result"], bc)
        _TPL[aid] = (tpl, hi.z - lo.z)
    if _TPL[aid] is None:
        return None
    tpl, h0 = _TPL[aid]
    root = bpy.data.objects.new(name or ("PH_" + aid), None); bpy.context.scene.collection.objects.link(root)
    for o in tpl:
        d = o.copy(); bpy.context.scene.collection.objects.link(d); d.parent = root
    s = height / max(1e-6, h0)
    root.scale = (s, s, s); root.rotation_euler.z = math.radians(turn); root.location = at
    return root


_STATS = {}
def _lum_stats(img):
    if img.name in _STATS:
        return _STATS[img.name]
    px = np.empty(len(img.pixels), np.float32); img.pixels.foreach_get(px)
    px = px.reshape(-1, 4)[::7, :3]
    lum = px @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    _STATS[img.name] = (float(lum.mean()), float(lum.std()) + 1e-4)
    return _STATS[img.name]


def _img(tex, mp, noncolor=False):
    p = os.path.join(PH, tex, mp + ".jpg")
    if not os.path.exists(p):
        return None
    im = bpy.data.images.load(p, check_existing=True)
    if noncolor:
        im.colorspace_settings.name = "Non-Color"
    return im


def retexture(m, tex, size=1.0, contrast=0.7, bump=0.4, rough=None, blend=0.25):
    """Multiply the material's base colour by the texture's normalised luminance (1-contrast .. 1+contrast) and add
    its relief. `size` = metres per texture tile. Returns True if the texture was found."""
    dif = _img(tex, "Diffuse")
    if dif is None or not m.use_nodes:
        return False
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = next((n for n in N if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        return False
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / size,) * 3
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    def tex_node(img):
        t = N.new("ShaderNodeTexImage"); t.image = img; t.projection = "BOX"; t.projection_blend = blend
        L.new(mp.outputs[0], t.inputs["Vector"]); return t
    td = tex_node(dif)
    bw = N.new("ShaderNodeRGBToBW"); L.new(td.outputs["Color"], bw.inputs[0])
    mean, std = _lum_stats(dif)
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = max(0.0, mean - 2.2 * std); mr.inputs["From Max"].default_value = mean + 2.2 * std
    mr.inputs["To Min"].default_value = 1 - contrast; mr.inputs["To Max"].default_value = 1 + contrast
    L.new(bw.outputs[0], mr.inputs["Value"])
    mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
    bc = b.inputs["Base Color"]
    if bc.is_linked:
        L.new(bc.links[0].from_socket, mul.inputs["A"])
    else:
        mul.inputs["A"].default_value = bc.default_value
    cmb = N.new("ShaderNodeCombineXYZ")
    for k in range(3):
        L.new(mr.outputs["Result"], cmb.inputs[k])
    L.new(cmb.outputs[0], mul.inputs["B"]); L.new(mul.outputs["Result"], bc)
    disp = _img(tex, "Displacement", True)
    if disp is not None and bump > 0:
        bn = N.new("ShaderNodeBump"); bn.inputs["Strength"].default_value = bump; bn.inputs["Distance"].default_value = 0.02 * size
        L.new(tex_node(disp).outputs["Color"], bn.inputs["Height"])
        nin = b.inputs["Normal"]
        if nin.is_linked:
            L.new(nin.links[0].from_socket, bn.inputs["Normal"])
        L.new(bn.outputs["Normal"], nin)
    rimg = _img(tex, "Rough", True)
    if rimg is not None and rough is not None:
        rr = N.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = max(0, rough - 0.2); rr.inputs["To Max"].default_value = min(1, rough + 0.2)
        L.new(tex_node(rimg).outputs["Color"], rr.inputs["Value"]); L.new(rr.outputs["Result"], b.inputs["Roughness"])
    return True
