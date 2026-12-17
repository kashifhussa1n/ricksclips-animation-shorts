"""Check a fresh install: Python packages, ffmpeg, Blender 4.5, then render one test still of the example scene.

usage: python tools/verify.py            (writes renders/verify/still_30fps_02.40s.jpg)
"""
import importlib, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kitcfg import ROOT, tool

ok = True
def check(label, cond, hint=""):
    global ok
    print(f"  [{'ok' if cond else 'FAIL'}] {label}" + ("" if cond else f"  -> {hint}"))
    ok &= bool(cond)

print("Python packages")
for mod, pkg in (("numpy", "numpy"), ("cv2", "opencv-python-headless"), ("PIL", "pillow"),
                 ("fontTools", "fonttools"), ("faster_whisper", "faster-whisper")):
    try:
        importlib.import_module(mod); check(pkg, True)
    except Exception as e:
        check(pkg, False, f"pip install -r requirements.txt ({e})")

print("Tools")
ff = tool("ffmpeg"); check("ffmpeg", ff, "install ffmpeg and put it on PATH, or set the FFMPEG environment variable")
bl = tool("blender"); check("blender", bl, "set \"blender\" in config.json or the BLENDER environment variable")
if bl:
    v = subprocess.run([bl, "-b", "--factory-startup", "--version"], capture_output=True, text=True).stdout
    m = re.search(r"Blender (\d+)\.(\d+)", v)
    check(f"Blender version {m.group(0) if m else '?'} (4.5 LTS expected)", m and (int(m.group(1)), int(m.group(2))) >= (4, 5),
          "install Blender 4.5 LTS from blender.org")
check("font assets/fonts/Montserrat-Black.ttf", os.path.exists(os.path.join(ROOT, "assets", "fonts", "Montserrat-Black.ttf")))
check("character cards assets/char", os.path.exists(os.path.join(ROOT, "assets", "char", "parts.json")),
      "python src/draw_character.py assets/char && python src/make_normals.py assets/char")

if ok:
    print("Test still (Blender, about a minute the first time)")
    out = os.path.join(ROOT, "renders", "verify")
    r = subprocess.run([bl, "-b", "--factory-startup", "-P", os.path.join(ROOT, "src", "build_scene.py"), "--",
                        "--fps", "30", "--mode", "stills", "--times", "2.4", "--pct", "25", "--samples", "8", "--out", out],
                       cwd=ROOT, capture_output=True, text=True)
    still = os.path.join(out, "still_30fps_02.40s.jpg")
    good = r.returncode == 0 and os.path.exists(still) and os.path.getsize(still) > 5000
    check(f"render {os.path.relpath(still, ROOT)}", good, "see the Blender log below")
    if not good:
        print(r.stdout[-3000:], r.stderr[-2000:])
    else:
        audit = os.path.join(out, "audit.txt")
        if os.path.exists(audit):
            print("  shot checker:", open(audit, encoding="utf-8").read().strip().splitlines()[-1])

print("\nALL GOOD" if ok else "\nFix the FAIL lines above and run again.")
sys.exit(0 if ok else 1)
