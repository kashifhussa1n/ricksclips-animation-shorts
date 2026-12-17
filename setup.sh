#!/bin/sh
# Set up the kit on macOS/Linux: venv + packages, config.json with your Blender path, then verify (renders one test still).
# usage: ./setup.sh /path/to/blender
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
if [ -n "$1" ]; then printf '{\n  "blender": "%s"\n}\n' "$1" > config.json; fi
.venv/bin/python tools/verify.py
