---
name: cutout-shorts
description: Make a vertical animated story Short (1080x1920, 30 fps) in Blender 4.5 EEVEE. Flat 2D cut-out characters with emoji-range faces act in a lit golden-hour 3D world, under a camera that glides and never stops, with word-by-word captions. Takes a story through script, voice, word timings, storyboard, build, shot check and render. Use when asked to make, continue or fix a cut-out Short with this kit.
---

# Cut-out Shorts in Blender

Paths are relative to this kit's folder. Blender is launched with `python tools/render.py <args>`, which reads the
Blender path from `config.json` or `BLENDER`. Tools that run outside Blender use the kit's venv, `.venv/Scripts/python`
on Windows and `.venv/bin/python` on macOS and Linux; it is written `PY` below. If anything is missing, run
`PY tools/verify.py`. Read `docs/LOOK.md`, `docs/CAMERA.md`, `docs/FRAMING.md` and `docs/CHARACTER_DESIGN.md` before you design characters or
change a scene.

Stop for the user's OK at the four stops marked **STOP**. Between stops, keep going without asking.

## Locked by default
- **Camera engine** (`docs/CAMERA.md`): bezier keys on the camera and its look-at target, auto-clamped. There is a key
  before 0 s and after the end, so the camera moves on the first and last frame. The focal length is animated
  (25-32 mm), DOF sits on the character at f/1.8, motion blur uses shutter 0.5, and timing is in seconds
  (`F(t) = 1 + t*FPS`).
- **Animation:** eased bezier body moves, instant face swaps (constant keys), breathing drivers.
- **Look** (`docs/LOOK.md`): golden-hour sun beyond the subject, haze, wet floor, bloom, AgX. Lit cards with a
  paper-white face and a bold black outline.
- **Frame rate:** 30 fps.

## 1. Story
Pick a true or relatable story with a clear turn: someone does something odd, gets doubted, and is proven right. A big
emotional swing also works, such as shock, then worry, then joy. For true stories, every fact needs two independent
sources, listed in `videos/<slug>/sources.md`. **STOP 1:** give the story in two sentences, with the sources. Wait for
the user's go.

## 2. Script
Write 55-80 seconds, one sentence per line, in `videos/<slug>/script.txt`. Include:
- a hook in the first 3 s: the odd act and the stakes
- the doubt, as a quoted line
- the stakes
- a recurring funny object or line
- the test
- the real fact ("You see, ...")
- one simple picture a child would get
- a payoff that calls back the funny object

Use present tense and keep every line under 20 words. Every line names something to show and an emotion to act.
**STOP 2:** the script. Once it is approved, use it word for word.

## 3. Voice and word timings
The user records or generates the voice, with commercial rights, and saves it as `videos/<slug>/vo.wav` (or mp3/m4a).
Then run:
```
PY src/words.py videos/<slug>/vo.wav videos/<slug>/words.json --script videos/<slug>/script.txt
```
Every cut, face swap, pose change and caption is timed from `words.json`.

## 4. Storyboard
Write `videos/<slug>/storyboard.md` with one row per shot, 14-20 shots a minute. Each row gives the word the shot
starts on, the line, the place, who is in it, the **emotion** (face) and **pose** they act, the effects and the camera
move. Places and angles change at cuts, and the camera never stops. Vary shot sizes: close-up, medium, wide and prop
insert. **STOP 3:** the storyboard.

## 5. Build (in `src/`)
- `build_scene.py`: the scene. It holds the world and sky, sets, props, character rig, camera keys (`CAM_KEYS`,
  `LENS_KEYS`), acting (pose and face timelines), compositor and render. Copy it per video and change the sets, keys
  and timelines. Flags:
  - `--fps`
  - `--mode stills|anim`
  - `--times`
  - `--pct`
  - `--samples`
  - `--out`
  - `--fill 0|1` (cool fill)
  - `--cam ours|kit` (kit is for comparison only)
  - `--char <dir>` (another character's cards)
  - `--audit 0|1`
  - `--pop 1|0` (character pop, on by default; see `docs/LOOK.md`)
  - `--popk <k>` (strength of the character lift, 3.4 by default)
- Character parts: `draw_character.py` draws the cards, and `make_normals.py` bakes their dome normal maps. Re-run
  `make_normals.py` after any redraw: `PY src/draw_character.py assets/char` then `PY src/make_normals.py assets/char`.
  Each face is its own card (`face_neutral`, `face_blink`, `face_shock`, `face_nervous`, `face_happy`). Add more faces
  toward the full emoji range: laughing, crying, angry, smug, love, sleepy, sick, thinking, scared, embarrassed.
- `skill/` modules:
  - The lit cards live in `card_mat` in `build_scene.py`. The dome normals and the sun's side of the screen give a lit
    side, a light lavender shade crescent and a warm rim. The values are in `CARD_LIT`.
  - `shade.py`: cast shade. A character in a tree's or building's shadow goes down to its shade colour, never black.
  - `sunaim.py`: `aim_sun_dir()` puts the sun beyond the subject per shot, so shadows run toward the lens. `cool_fill()`
    adds the shadowless cool fill that makes shaded walls violet.
  - `poses.py`: the pose library and its helpers.
    - Poses: stand, point, pointL, raise, cheer, lift, shrug, stunned, hold, thumb, wave, facepalm, lean, sneak.
    - Helpers: `key_pose`, `hold_pose`, `wave`, and `hold(R, prop, "L"|"R")` for props in mittens.
  - `fx.py`: `puff` (dust or smoke), `rings` (sound), `flame`, `falling` (debris or confetti), `bubbles`.
  - `models.py`: `place_model(path, height=, turn=, at=)` loads a downloaded .glb or .gltf at real size. The feature
    demo (`--demo kit`) holds `assets/models/toy.glb` if you add one; otherwise it holds a built-in toy rocket.
  - `audit.py`: the shot checker (step 6).
  - `camkit.py`: comparison-only camera ideas (`--cam kit`).
- **Downloaded models:** prefer CC0; use CC BY only with credit; never use NC or ND. Put the file in `assets/models/`,
  then log it before use:
  `PY src/model_info.py assets/models/<file>.glb --log "<video>, <shot>" [--title --author --license --link]`.
  Give the user the credit line it prints, for the video description.

## 6. Check every shot
```
python tools/render.py --fps 30 --mode stills --times <t,...> --pct 50 --samples 24 --out review/<n>
```
Every build runs the shot checker and writes `<out>/audit.txt`, sampled every 0.25 s. It reports:
- `head-cut`: the head is cropped by a frame edge
- `in-band`: the face is in the caption band, 64-77 % down
- `hidden` / `body-hidden`: something is between the lens and the face or chest
- `no-person`: no character in frame

Fix until it reports 0 faults and every still matches its storyboard row. **STOP 4:** show the board and the audit.
Render once the user says OK.

## 7. Render and finish
```
python tools/render.py --fps 30 --mode anim --pct 100 --samples 32 --out renders/frames_30
PY src/captions.py renders/frames_30 videos/<slug>/words.json 30 renders/<Title>.mp4 --audio videos/<slug>/vo.wav
```
Captions use Montserrat Black (SIL OFL): lowercase, white with an ink outline, at 70 % height, one word at a time
(short words are paired). Each pops in 0.08 s before its word. Rendering takes about 2.4 s a frame on a mid-range GPU,
which is about 1.6 h for an 80-second Short. Check the MP4 with ffprobe and watch it all the way through before calling
it done.


## Writing and directing
Before the script step, read `references/script-playbook.md`. For hooks, beats and shot lists, `references/directing-guide.md` goes deeper.
