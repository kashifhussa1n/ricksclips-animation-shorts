"""Where the tools live on this PC. Order: config.json in the kit root, then environment variables, then PATH.

config.json (copy config.example.json):  {"blender": "C:/Program Files/Blender Foundation/Blender 4.5/blender.exe"}
ffmpeg is taken from FFMPEG or PATH (src/captions.py and src/words.py read FFMPEG too).
Environment:  BLENDER=<path to blender>   FFMPEG=<path to ffmpeg>
"""
import json, os, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _cfg():
    p = os.path.join(ROOT, "config.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    return {}

def tool(name):
    """Path of 'blender' or 'ffmpeg', or None if it cannot be found."""
    v = _cfg().get(name) or os.environ.get(name.upper())
    if v:
        return v if (os.path.exists(v) or shutil.which(v)) else None
    return shutil.which(name)
