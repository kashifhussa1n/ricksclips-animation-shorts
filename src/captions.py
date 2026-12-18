"""Word-by-word captions (kit idea: kit/caption.js), burned onto a rendered frame sequence.

usage: python captions.py <frames dir> <words.json> <fps> <out.mp4> [--audio voice.wav]

Style: Montserrat Black, lowercase, 78 px, white with an ink outline and a soft drop shadow, centred at 70 % of the
frame height (clear of faces, which the shot checker keeps out of the 64-77 % band). One word at a time; words of
three letters or fewer pair with the next ("the letter", "he passed"). Each caption appears 0.08 s before its first
word, pops in over 0.12 s (0.82 -> 1.025 -> 1.0) and holds until the next caption.
"""
import argparse, glob, json, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FONT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts", "Montserrat-Black.ttf")
SIZE, STROKE, Y = 78, 9, 0.70           # 78 px font (user: max 80 px); the pop overshoot is capped so it peaks at 80 px
LEAD, POP = 0.08, 0.12

def groups(words):
    out, i = [], 0
    while i < len(words):
        g = [words[i]]
        if len(words[i]["w"].strip(".,!?\"'")) <= 3 and i + 1 < len(words):
            g.append(words[i + 1]); i += 1
        out.append(dict(text=" ".join(w["w"] for w in g).lower(), start=g[0]["start"] - LEAD, end=g[-1]["end"]))
        i += 1
    for a, b in zip(out, out[1:]):
        a["end"] = b["start"]                                # hold until the next caption starts
    if out:
        out[-1]["end"] += 0.6
    return out

def draw(text, scale):
    font = ImageFont.truetype(FONT, max(8, int(SIZE * scale)))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    bb = d.textbbox((0, 0), text, font=font, stroke_width=int(STROKE * scale))
    x = (W - (bb[2] - bb[0])) / 2 - bb[0]; y = H * Y - (bb[3] - bb[1]) / 2 - bb[1]
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((x + 4, y + 7), text, font=font, fill=(10, 8, 20, 150), stroke_width=int(STROKE * scale), stroke_fill=(10, 8, 20, 150))
    im = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), im)
    ImageDraw.Draw(im).text((x, y), text, font=font, fill=(255, 255, 255, 255), stroke_width=int(STROKE * scale), stroke_fill=(14, 12, 22, 255))
    return im

def pop(u):
    if u >= 1:
        return 1.0
    return 0.82 + (1.025 - 0.82) * (u / 0.6) if u < 0.6 else 1.025 + (1.0 - 1.025) * ((u - 0.6) / 0.4)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames"); ap.add_argument("words"); ap.add_argument("fps", type=float); ap.add_argument("out")
    ap.add_argument("--audio"); ap.add_argument("--crf", default="16")
    ap.add_argument("--start", type=float, default=0.0, help="v7: the frames start at this time (a clip from mid-video)")
    a = ap.parse_args()
    caps = groups(json.load(open(a.words, encoding="utf-8")))
    frames = sorted(glob.glob(os.path.join(a.frames, "f_*.jpg")))
    tmp = tempfile.mkdtemp(prefix="caps_"); blank = None; cache = {}
    for n in range(len(frames)):
        t = a.start + n / a.fps
        cur = next((c for c in caps if c["start"] <= t < c["end"]), None)
        p = os.path.join(tmp, f"c_{n + 1:04d}.png")
        if cur is None:
            if blank is None:
                blank = os.path.join(tmp, "blank.png"); Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
            os.link(blank, p) if hasattr(os, "link") else Image.open(blank).save(p)
            continue
        s = round(pop((t - cur["start"]) / POP), 3)
        k = (cur["text"], s)
        if k not in cache:
            cache[k] = os.path.join(tmp, f"k_{len(cache)}.png"); draw(cur["text"], s).save(cache[k])
        os.link(cache[k], p)
    first = int(os.path.basename(frames[0])[2:6])
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(a.fps), "-start_number", str(first), "-i", os.path.join(a.frames, "f_%04d.jpg"),
           "-framerate", str(a.fps), "-i", os.path.join(tmp, "c_%04d.png")]
    if a.audio:
        cmd += ["-ss", f"{a.start:.3f}", "-i", a.audio]
    cmd += ["-filter_complex", "[0][1]overlay=format=auto", "-c:v", "libx264", "-preset", "slow", "-crf", a.crf,
            "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if a.audio:   # v5: voice to -14 LUFS (all four reference Shorts measure -14.0 to -14.1), true peak -1.5 dB
        cmd += ["-af", f"apad,atrim=0:{len(frames) / a.fps:.3f},loudnorm=I=-14:TP=-1.5:LRA=11",   # pad: the end hold outlasts the voice
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
    subprocess.run(cmd + [a.out], check=True)
    print("CAPTIONS", len(caps), "captions ->", a.out)

if __name__ == "__main__":
    main()
