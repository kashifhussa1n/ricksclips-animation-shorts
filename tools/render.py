"""Run the scene builder in Blender without typing Blender's path.

usage: python tools/render.py [--script <file in src/>] <build args...>
e.g.   python tools/render.py --script tea_duel.py --mode stills --strip 1 --pct 50 --samples 24 --out review/v1
       python tools/render.py --script tea_duel.py --mode anim --pct 100 --samples 32 --audit 0 --out renders/tea_frames
       python tools/render.py --fps 30 --mode stills --times 0.5,2.4,4.6 --pct 50 --samples 24 --out review/demo
--script defaults to build_scene.py (the 6-second one-character demo). tea_duel.py is the full-video build.
"""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kitcfg import ROOT, tool

def main(args):
    b = tool("blender")
    if not b:
        sys.exit("Blender not found: set \"blender\" in config.json or the BLENDER environment variable.")
    script = "build_scene.py"
    if "--script" in args:
        i = args.index("--script"); script = args[i + 1]; args = args[:i] + args[i + 2:]
    cmd = [b, "-b", "--factory-startup", "-P", os.path.join(ROOT, "src", script), "--", *args]
    return subprocess.call(cmd, cwd=ROOT)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
