"""Poly Haven (CC0) asset tool (from Mr. Quad's kit, scripts/polyhaven.py; Tea Duel set added 2026-12-18). Poly Haven is the source for EVERY texture, HDRI sky and prop model.

  python -I polyhaven.py search <words...> [--type textures|hdris|models] [--cat skies]   # find ids (catalogue cached)
  python -I polyhaven.py size   <kind> <id> [--res 1k]                                   # bytes it would download
  python -I polyhaven.py get    <kind>:<id> ... [--res 1k|2k|4k] [--assets DIR]           # download (kind = tex | model | hdri)
  python -I polyhaven.py kit    [--assets DIR] [--yes]                                   # the exact Salted Cows set (sizes; --yes fetches)

Folder layout (every material helper in kit/ depends on these exact names):
  textures -> ASSETS/<id>/{Diffuse,nor_gl,Rough,Displacement,AO,arm}.jpg      (flat names, 1k default)
  models   -> ASSETS/<id>/<id>_<res>.gltf + .bin + textures/...                (glTF with all includes)
  hdris    -> ASSETS/dl_hdri/<id>_<res>.hdr                                    (puresky skies; 4k for hero skies, 2k otherwise)
A ".done" marker in each folder makes re-runs skip it. Downloads need the user's yes first (list files + sizes with `size`/`kit`).
"""
import os, sys, json, urllib.request

UA = {"User-Agent": "cartoon-short/1.0"}
API = "https://api.polyhaven.com"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ASSETS = os.path.abspath(os.path.join(HERE, "..", "..", "assets", "polyhaven"))
MAPS = ("Diffuse", "nor_gl", "Rough", "Displacement", "AO", "arm")

# The exact Poly Haven set that built Salted Cows (ids as on polyhaven.com).
TEA_DUEL = {   # our Japanese town set: (id, res)
    "hdri": [("kloofendal_48d_partly_cloudy_puresky", "4k"),   # day street + hall windows
             ("qwantani_sunrise_puresky", "4k"),               # the sunrise bridge
             ("kloppenheim_07_puresky", "4k")],                # the tea room's moonlit window
    "tex": [("stone_pavers", "2k"), ("japanese_stone_wall", "1k"), ("hinoki_planks", "1k"), ("japanese_cedar_planks", "1k"),
            ("weathered_planks", "1k"), ("clay_plaster", "1k"), ("white_plaster_rough_01", "1k"), ("clay_roof_tiles", "1k"),
            ("grey_roof_tiles", "1k"), ("tatami_mat", "1k"), ("lacquered_cherry_wood", "1k"), ("japanese_cedar_bark", "1k"),
            ("sakura_bark", "1k"), ("bamboo_veneer", "1k")],
    "model": [("wooden_barrels_01", "1k"), ("wooden_crate_01", "1k"), ("wooden_bucket_01", "1k"), ("wooden_lantern_01", "1k"),
              ("ceramic_vase_02", "1k"), ("boulder_01", "1k"), ("rock_07", "1k")],
}
SALTED_COWS = {
    "hdri": ["kloofendal_48d_partly_cloudy_puresky",   # ALL day sets (4k)
             "kloppenheim_07_puresky"],                # ALL night sets (4k)
    "tex": ["sparse_grass", "park_dirt", "brown_mud_dry", "rocky_trail", "forest_ground_04", "dry_ground_01", "leafy_grass",
            "gravel_road", "raked_dirt", "dirt_floor",                                # ground layers
            "pine_bark", "rough_wood", "weathered_planks", "weathered_plank_siding",  # fences, barns, ramp, jetty
            "rusty_metal_04",                                                         # silo, windmill, roof hood, scale
            "white_plaster_rough_01", "castle_brick_01",                              # town / Wall Street walls, chinking
            "hessian_230", "hessian_380", "rough_linen",                              # sacks, canvas, rope, money bags
            "reed_roof_04", "bamboo_veneer", "lacquered_cherry_wood"],                # props_lib extras
    "model": ["grass_medium_01", "grass_bermuda_01", "island_tree_02", "boulder_01", "rock_07", "stone_01", "barrel_03",
              "wooden_bucket_01", "wooden_crate_01", "ceramic_vase_02", "painted_wooden_stool", "Lantern_01",
              "dry_branches_medium_01",
              # sets.py loads these from assets/dl_ph_models/<id> (a "sub/id" entry keeps that folder)
              "dl_ph_models/wooden_barrels_01", "dl_ph_models/wooden_crate_01", "dl_ph_models/dead_tree_trunk",
              "dl_ph_models/tree_stump_01", "dl_ph_models/street_lamp_01", "dl_ph_models/watering_can_metal_01"],
}
# Not on Poly Haven (documented CC0 / PD exceptions, see references/03): Quaternius cow glb (in kit), Quaternius horse,
# OpenGameArt CC0 chicken, NASA LROC moon colour map (public domain), Mixkit fire footage flipbook.


def _get(url, path=None):
    data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()
    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(data)
    return data


def files(aid):
    return json.loads(_get(f"{API}/files/{aid}"))


def plan(kind, aid, res):
    """[(url, relative_path, bytes)] for one asset. aid may be "sub/id" to save under assets/sub/id."""
    f = files(aid.split("/")[-1]); out = []
    if kind == "hdri":
        h = f["hdri"][res]["hdr"]; out.append((h["url"], os.path.join("dl_hdri", os.path.basename(h["url"])), h.get("size", 0)))
    elif kind == "model":
        g = f["gltf"][res]["gltf"]; out.append((g["url"], os.path.join(aid, os.path.basename(g["url"])), g.get("size", 0)))
        for rel, inc in g.get("include", {}).items():
            out.append((inc["url"], os.path.join(aid, rel), inc.get("size", 0)))
    else:
        for mp in MAPS:
            if mp in f and res in f[mp]:
                x = f[mp][res].get("jpg") or f[mp][res].get("png")
                out.append((x["url"], os.path.join(aid, mp + ".jpg"), x.get("size", 0)))
    return out


def fetch(kind, aid, assets, res):
    marker = os.path.join(assets, aid, ".done")
    if kind != "hdri" and os.path.exists(marker):
        print("have", aid); return
    for url, rel, _ in plan(kind, aid, res):
        dst = os.path.join(assets, rel)
        if kind == "hdri" and os.path.exists(dst):
            print("have", rel); continue
        _get(url, dst); print("got ", rel)
    if kind != "hdri":
        open(marker, "w").write("ok")


def catalogue(t):
    cache = os.path.join(HERE, f"ph_{t}.json")
    if not os.path.exists(cache):
        open(cache, "wb").write(_get(f"{API}/assets?t={t}"))
    return json.load(open(cache, encoding="utf8"))


def main(a):
    def opt(k, d):
        return a[a.index(k) + 1] if k in a else d
    res = opt("--res", "1k"); assets = os.path.abspath(opt("--assets", DEFAULT_ASSETS))
    cmd = a[0] if a else "help"
    if cmd == "search":
        t = opt("--type", "textures"); cat = opt("--cat", None)
        skip = {t, cat, res, opt("--assets", None)}
        words = [w.lower() for w in a[1:] if not w.startswith("--") and w not in skip]
        for aid, m in catalogue(t).items():
            hay = " ".join([aid, m.get("name", "")] + m.get("tags", []) + m.get("categories", [])).lower()
            if all(w in hay for w in words) and (not cat or cat in m.get("categories", [])):
                print(f"{aid:40s} {m.get('name','')}  [{', '.join(m.get('categories', [])[:4])}]")
    elif cmd == "size":
        p = plan(a[1], a[2], res); print(f"{a[1]}:{a[2]} {res}: {len(p)} files, {sum(x[2] for x in p)/1e6:.1f} MB")
    elif cmd == "get":
        for item in a[1:]:
            if ":" in item and not item.startswith("--"):
                k, aid = item.split(":", 1); fetch(k, aid, assets, "4k" if k == "hdri" and res == "1k" else res)
    elif cmd == "kit":
        total = 0
        for k, ids in SALTED_COWS.items():
            for aid in ids:
                r = "4k" if k == "hdri" else res
                p = plan(k, aid, r); mb = sum(x[2] for x in p) / 1e6; total += mb
                have = os.path.exists(os.path.join(assets, aid, ".done")) or (
                    k == "hdri" and all(os.path.exists(os.path.join(assets, x[1])) for x in p))
                print(f"{k:5s} {aid:40s} {mb:7.1f} MB {'(have)' if have else ''}")
                if "--yes" in a and not have:
                    fetch(k, aid, assets, r)
        print(f"total {total:.0f} MB -> {assets}")
    elif cmd == "tea":   # python -I polyhaven.py tea [--yes]
        total = 0
        for k, items in TEA_DUEL.items():
            for aid, r in items:
                p = plan(k, aid, r); mb = sum(x[2] for x in p) / 1e6; total += mb
                print(f"{k:5s} {aid:40s} {r} {mb:7.1f} MB", flush=True)
                if "--yes" in a:
                    fetch(k, aid, assets, r)
        print(f"total {total:.0f} MB -> {assets}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
