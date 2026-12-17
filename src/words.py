"""Word timings from the voiceover (kit idea: tools/words.mjs), with faster-whisper on this PC.

usage: python words.py <voice.wav|mp3|m4a> <out words.json> [--script script.txt] [--model small.en]

Writes [{ "i", "w", "start", "end" }] in seconds. With --script, the recognised words are lined up against the approved
script (difflib) so the captions use the script's exact spelling and punctuation while keeping whisper's timings.
Every cut, face swap and caption is timed from this file.
"""
import argparse, difflib, json, re

def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio"); ap.add_argument("out")
    ap.add_argument("--script"); ap.add_argument("--model", default="small.en")
    ap.add_argument("--device", default="cpu", help="cpu (default, fast enough for a 1-2 minute voice) or cuda (needs the CUDA 12 cuBLAS/cuDNN DLLs)")
    a = ap.parse_args()
    from faster_whisper import WhisperModel
    model = WhisperModel(a.model, device=a.device, compute_type="float16" if a.device == "cuda" else "int8")
    segs, _ = model.transcribe(load(a.audio), word_timestamps=True, vad_filter=False, beam_size=5)
    heard = [dict(w=w.word.strip(), start=round(w.start, 3), end=round(w.end, 3)) for s in segs for w in s.words]
    words = heard
    if a.script:
        script = open(a.script, encoding="utf-8-sig").read().split()
        sm = difflib.SequenceMatcher(a=[norm(w["w"]) for w in heard], b=[norm(w) for w in script], autojunk=False)
        words = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
                for k in range(j2 - j1):
                    words.append(dict(w=script[j1 + k], start=heard[i1 + k]["start"], end=heard[i1 + k]["end"]))
            elif j2 > j1 and i2 > i1:                    # spread the script words over the heard span
                t0, t1 = heard[i1]["start"], heard[i2 - 1]["end"]; n = j2 - j1
                for k in range(n):
                    words.append(dict(w=script[j1 + k], start=round(t0 + (t1 - t0) * k / n, 3), end=round(t0 + (t1 - t0) * (k + 1) / n, 3)))
            elif j2 > j1:                                # script words whisper missed: squeeze them after the last word
                t = words[-1]["end"] if words else 0.0
                for k in range(j2 - j1):
                    words.append(dict(w=script[j1 + k], start=t, end=t + 0.05)); t += 0.05
    out = [dict(i=i, **w) for i, w in enumerate(words)]
    json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1)
    for w in out:
        print(f"{w['i']:3d}  {w['start']:6.2f}-{w['end']:6.2f}  {w['w']}")

def load(path):
    """Decode any audio to 16 kHz mono float32 with ffmpeg (avoids PyAV version clashes)."""
    import subprocess, numpy as np
    raw = subprocess.run([__import__("os").environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)

if __name__ == "__main__":
    main()
