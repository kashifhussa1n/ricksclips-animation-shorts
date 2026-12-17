"""Contact sheet of shot stills, each with its caption burned in as it will look in the video.

usage: python make_board.py <stills dir> <words.json> <out.jpg> [--cols 6] [--nocaps]
Reads <stills dir>/shots.json (written by tea_duel.py) for shot numbers, times and lines.
Also writes <stills dir>/captioned/ with each still at full size plus its caption.
"""
import argparse, glob, json, os, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import captions

ap = argparse.ArgumentParser()
ap.add_argument("dir"); ap.add_argument("words"); ap.add_argument("out"); ap.add_argument("--cols", type=int, default=6)
ap.add_argument("--nocaps", action="store_true")
a = ap.parse_args()
shots = json.load(open(os.path.join(a.dir, "shots.json")))
caps = captions.groups(json.load(open(a.words, encoding="utf-8")))
os.makedirs(os.path.join(a.dir, "captioned"), exist_ok=True)
tiles = []
for s in shots:
    f = glob.glob(os.path.join(a.dir, f"shot_{s['n']}_*.jpg"))
    if not f:
        continue
    im = Image.open(f[0]).convert("RGBA")
    if not a.nocaps:
        cur = next((c for c in caps if c["start"] <= s["still"] < c["end"]), None)
        if cur:
            ov = captions.draw(cur["text"], 1.0).resize(im.size, Image.LANCZOS)
            im = Image.alpha_composite(im, ov)
    im = im.convert("RGB"); im.save(os.path.join(a.dir, "captioned", os.path.basename(f[0])), quality=92)
    tiles.append((s, im))
TW = 360; TH = int(TW * 16 / 9); LAB = 64
cols = a.cols; rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (cols * TW + (cols + 1) * 8, rows * (TH + LAB) + (rows + 1) * 8), (24, 22, 30))
font = ImageFont.truetype(captions.FONT, 22); small = ImageFont.truetype(captions.FONT, 15)
d = ImageDraw.Draw(sheet)
for i, (s, im) in enumerate(tiles):
    x = 8 + (i % cols) * (TW + 8); y = 8 + (i // cols) * (TH + LAB + 8)
    sheet.paste(im.resize((TW, TH), Image.LANCZOS), (x, y))
    d.text((x + 4, y + TH + 4), f"{s['n']}  {s['still']:.1f}s  ({s['place']})", font=font, fill=(255, 214, 120))
    line = s["line"] if len(s["line"]) < 44 else s["line"][:42] + "..."
    d.text((x + 4, y + TH + 34), line, font=small, fill=(220, 220, 230))
sheet.save(a.out, quality=90)
print("board", len(tiles), "->", a.out)
