"""What a downloaded model is, and its credit (kit idea: tools/model-info.mjs + models/LICENSES.md).

usage: python model_info.py assets/models/<file>.glb [--log "used in: <video>, <shot>"] [--title T --author A --license L --link URL]

Reads the credit Sketchfab writes into a .glb (title, author, licence, link), its size, triangles and materials.
With --log it appends an entry to assets/models/CREDITS.md and prints the line to paste into the video description.
Pass --title/--author/--license/--link for anything the file does not carry (take them from the model's page).
Licences: CC0 needs no credit (credit anyway); CC BY needs the credit line; never use NC (non-commercial) or ND models.
"""
import argparse, json, os, re, struct, sys

def read_gltf(path):
    b = open(path, "rb").read()
    if b[:4] == b"glTF":
        n = struct.unpack_from("<I", b, 12)[0]
        return json.loads(b[20:20 + n].decode("utf-8")), len(b)
    return json.loads(b.decode("utf-8")), len(b)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--log")
    for k in ("title", "author", "license", "link"):
        ap.add_argument("--" + k)
    a = ap.parse_args()
    j, size = read_gltf(a.file)
    ex = (j.get("asset") or {}).get("extras") or {}
    info = dict(title=a.title or ex.get("title"), author=a.author or ex.get("author"),
                license=a.license or ex.get("license"), link=a.link or ex.get("source"))
    tris = 0
    for m in j.get("meshes", []):
        for p in m.get("primitives", []):
            if p.get("mode", 4) != 4:
                continue
            acc = j["accessors"][p["indices"]] if "indices" in p else j["accessors"][p["attributes"]["POSITION"]]
            tris += acc["count"] / 3
    print(f"file:      {a.file} ({size / 1e6:.2f} MB)")
    for k, v in info.items():
        print(f"{k + ':':10s} {v or '(not in the file: take it from the model page)'}")
    print(f"triangles: {int(tris):,}" + ("  (over 100k: renders slow down; pick a lighter model)" if tris > 100000 else ""))
    print(f"materials: {', '.join(m.get('name', '?') for m in j.get('materials', [])) or 'none'}; textures: {len(j.get('images', []))}")
    lic = (info["license"] or "").upper()
    tokens = re.split(r"[\s\-_/]+", lic)
    if "NC" in tokens or "ND" in tokens or "NONCOMMERCIAL" in lic.replace("-", "").replace(" ", ""):
        print("WARNING: non-commercial or no-derivatives licence: do not use in monetised videos", file=sys.stderr)
    if a.log:
        if not all(info.values()):
            sys.exit("missing credit fields: pass --title/--author/--license/--link from the model's page")
        short = "CC0" if "CC0" in lic or "PUBLIC DOMAIN" in lic else "CC-BY" if "BY" in lic else info["license"]
        line = f'{info["title"]} by {info["author"]} [{short}] ({info["link"]})'
        cred = os.path.join(os.path.dirname(os.path.abspath(a.file)), "CREDITS.md")
        new = not os.path.exists(cred)
        with open(cred, "a", encoding="utf-8") as f:
            if new:
                f.write("# Model credits\n\nOne entry per model. Paste the credit lines into the video description.\n")
            f.write(f"\n## {os.path.basename(a.file)}\n- Title: {info['title']}\n- Author: {info['author']}\n- Link: {info['link']}\n"
                    f"- Licence: {info['license']}\n- Used in: {a.log}\n- Credit line: {line}\n")
        print("credit line:", line)

if __name__ == "__main__":
    main()
