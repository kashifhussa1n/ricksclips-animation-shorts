---
name: our-blender-shorts
description: Make a vertical animated story Short (1080x1920, 30 fps) in Blender, with 2D cut-out characters that show emoji-range emotions, acting in a golden-hour 3D world (Gus look) under a camera that never stops (Rick's Clips motion). Takes a story through script, voice, word timings, storyboard, build, shot check and render. Use when asked to make, continue or fix one of our Shorts.
---

# Our skill: Blender cut-out Shorts

Everything lives in this folder (the repo root). Blender 4.5 LTS (`blender` on your PATH, or set its path in `config.json`).
Renderer: **Cycles** (`--look quad`, default since 2026-12-18, Mr. Quad's look); `--look v5` = the older EEVEE look.
Tools that run outside Blender use the project environment: `.venv\Scripts\python`.

Stop for the user's OK at the four stops marked **STOP**. Between stops, keep going without asking.

## Locked (do not change until the user says so)
- **Camera engine:** bezier keys on the camera and its look-at target (auto-clamped), a key before 0 s and after the end
  so it is moving on the first and last frame, animated focal length (25-38 mm), DOF on the character at **f/6.3**
  (was f/1.8; the user approved less blur on 2026-12-17 so backgrounds stay crisp like Gus), Blender motion blur
  (shutter 0.5), timing in seconds (`F(t) = 1 + t*FPS`) so 60 and 30 fps match.
- **Camera moves = the approved `build_scene.py` vocabulary, in EVERY shot.** The camera must travel, not drift:
  push-ins of 1-4 m with the lens ramping up, orbits of 20-60 deg (a whip of 60-90 deg in ~0.4 s on a beat),
  crane-outs that rise and pull back for reveals. A shot whose camera moves only 20-30 cm reads as static (the
  user rejected that on 2026-12-17). Write shots with `s.ring((t, c, d, yaw, h, lens), ...)` in `tea_duel.py`:
  c = the point between the heads (`s.head(a, b)`), so faces stay centred, `head_at` 0.40 down the frame.
- **Animation:** eased bezier body moves, instant face swaps (constant keys), breathing drivers.
- **v5 rules (2026-12-18, from Mr. Quad's kit, `--life 1` default, `--life 0` = the v4 behaviour):**
  - `change()` = hold, anticipation 20 % the other way ~5 f before, arrive 8 % past the pose on the beat, settle over
    ~8 f; the head follows the body 2 f late (overlap). Time each beat to land 2-4 f before its stressed word.
  - A face change to a big emotion (shock, gasp, furious, scared, ...) is a take: the card squashes 10 %, stretches
    7.5 %, settles (`Inst.take`, volume kept, pivot at the feet).
  - Moving holds: head and body drift on two slow sines (2.7 s, 4.1 s) so nobody is ever frozen.
  - Blinks: every 2-5 s at random, 3 frames, never in sync between characters (`key_faces()`).
  - Lip sync: `TALK = [(who, t0, t1)]`; mouths on 2s from `words.json`, open on each syllable's middle, half open at
    its edges, shut between words. Faces come from `assets/tea_v5` (each emotion + `_bl`, `_ta`, `_tb`).
  - Camera keys inside a shot share one slope per key (monotone cubic), so a whip lands into the drift instead of
    losing its speed in one frame. Out-and-back reveal: crane out on a line, hold the wide a beat, come back in.
  - One shadow direction per place: one shadowed sun; inside, one shadowed lamp, every other light shadowless
    (`one_sun_check()` prints `ONE-SUN ok` or FAIL).
- **v6 camera (user, 2026-12-18: "use his camera, and make it better, really huge zoom-outs and zoom-ins like Rick's
  Clips"):** every shot still travels, but each move is BIG and lands: crane-outs of 12-13 m that rise 5-6 m over the
  roofs, push-ins from 6-8 m to a two-shot or MCU, lens ramps 20-22 mm -> 28-33 mm. The move takes 0.5-0.9 s, lands on
  the stressed word, then settles into a slow drift (a few cm) until the cut: Mr. Quad's "move, land, hold", without
  his dead stop. Land no tighter than MCU (Rick: CU only 3 % of framings). Two-shots land at 3.0-3.4 m / 26-28 mm so
  nobody is cut at the edge. Write them in the `if QUAD:` branch of each shot.
- The kit camera ideas (`--cam kit`: auto-framing, rhythm rules, handheld wobble) stay a comparison option only.

## Look (v4, 2026-12-17: measured against Gus Tales frames)
The gap was never saturation. Gus frames are **warm** (Lab b* +9 to +22), **bright** (L 41-50 in daylight) and
**2-4x more textured**. Ours were cool (b* -10 to +7), dark (L 28-35) and flat. Keep all of these:
- Exposure +0.38; sun 7.2 warm (#FFBC7C); violet fill (not blue) 1.5; a warm shadowless bounce from the ground.
- The sky only looks blue: the light it throws on the set is warm peach (Light Path: camera rays see the sky).
- Compositor warm grade after saturation: lift (1, .97, 1.04) violet shadows, gain (1.06, 1, .88) golden highs.
- Textures on every set material (`add_texture`): wood grain + knots + plank seams, plaster grime toward the
  bottom + mottle, worn lacquer, fine painterly speckle everywhere. Fallen-leaf litter on every ground (`litter`).
- Dense set dressing: lantern strings, nobori banners, barrels, crates, bamboo, stone lanterns, boats, rocks.
- Characters: pen-tool faces (tapered ink strokes, thick-ringed eyes, D-shaped mouths, wobbly hand-drawn head
  outline), violet under the chin and on the side away from the light; a face never goes all violet when backlit
  (`skin_floor` 0.5). Long coats get a flapping back panel (`coat_tail`: a bending strip with swing/ripple shape
  keys driven by a damped spring from the body's motion + breeze).
- Measure new frames against the references with mean L, mean b* and fine texture (|img - blur(img)|).

## Look v6 (2026-12-18, Mr. Quad's: `src/skill/quadlook.py`)
- Cycles GPU (OptiX), OIDN denoise, seed 0, adaptive sampling off (no flicker), no motion blur (Rick: frames sharp),
  AgX "Medium High Contrast", exposure 0.95 (user 2026-12-18: brighter; street L ~45 like Gus 41-50). Samples 12-16 are enough with the denoiser.
- Skies: Poly Haven puresky HDRIs, one per place, switched on the cut (`hdri_world` + `set_place`): street and hall
  `kloofendal_48d_partly_cloudy_puresky`, bridge the same with his river-dawn gradient (rot 200 so its sun is out of
  frame), tea room `kloppenheim_07_puresky` tinted moon blue. The camera sees the sky saturated (1.3) with a warm
  horizon gradient; the lighting sees it clamped and tinted warm peach. Our toon clouds are hidden (`--clouds 1` keeps them).
- Real textures on every set material (`RETEX` list in `tea_duel.py`): the photo gives only luminance and relief, our
  colours stay (`retexture`: luminance x our hex, contrast 0.25-0.65, box projection, bump from Displacement).
- Characters sit IN the world (Mr. Quad's card): glow x0.72 (`--cardglow`) ADD a matte diffuse surface at 0.55 of the
  card colour (`--cardlit`), so lanterns, bounce light and cast shadows land on them; the glow keeps faces readable.
- Street = soft wet sheen (stone roughness 0.1-0.5 from the Rough map): characters, lanterns and sky reflect a little.
- The sun is not seen in mirrors (`sun.visible_glossy = False`): its image in the river blew out into a white blob.
  River mist 0.0002, anisotropy 0.1 (user: less sunrise glow, clearer water).
- Real props first, hand-built only as fallback: `quadlook.ph_model(id, height, at, turn, tint)` (barrels, crates, buckets).
- Sun angle 2.5 deg; haze 0.0003 (Cycles scatters ~3x more than EEVEE: 0.0009 washed the bridge out), river mist 0.0006
  with anisotropy 0.25 (forward scatter made a white blob under the sunrise); bloom threshold 2.2 / strength 0.3;
  compositor saturation 1.0 and only a light violet-shadow / gold-highlight grade (the light is already warm).
- Measured (40 % stills): L 37-45, S 80-132, b* +6 to +14 outdoors; the references are S 100-133.
- Assets: `python -I src\skill\polyhaven.py tea [--yes]` lists / fetches the set (140 MB, CC0, `assets/polyhaven/`).
  Ask the user before any new download (file, source, size).

## Framing for YouTube Shorts
- Faces in the middle: the right column (from ~80 % across, 40-92 % down) is under the like/comment/share buttons,
  the bottom ~20 % is under the title and channel, 64-77 % down is the caption band. The shot checker flags
  `ui-zone`, `in-band`, `head-cut`.
- Two people side by side: no more than ~1.5 m apart, or stage them in depth (one in the foreground, the other
  centred behind, the camera along the bridge/street) like Gus. Characters small at the sides only during a brief
  zoom-out (about a second), never for a whole shot.

## Review = stills only
Never render a preview video. Show still frames; `--strip 1` renders each shot's start, middle and end so camera
moves can be judged. Render the video only when the user says so.

## 1. Story
True or relatable story with a clear turn: someone does something odd, gets doubted, is proven right (or a big
emotional swing: shock -> worry -> joy). For true stories every fact needs two independent sources, listed in
`videos/<slug>/sources.md`. **STOP 1:** the story in two sentences (and sources). The user says go.

Research rules (Mr. Quad's study of 31 Rick's Clips Shorts, 2026-12-18):
- True stories win (median 9.9M views vs 3.9M for fiction / "what if"). Concept gate: a real event, one physical act
  you can show, a reason explainable in two sentences, one payoff picture.
- Search Shorts, TikTok and Reels with at least two phrasings first: if it has been done, pick another story.
- Open on the act itself ("He put a bronze ball in ..."), never a question or "you" (0.24M median).
- "You see, ..." is in all of the top 10. Title: "The [Object] That [Verb] [Thing]" or "Why [Group] [Did Odd Thing]";
  never "Science Behind", "Actually Work", "Hates You".
- Frame 0 is the thumbnail: the character mid-act with the key object.
- Flops look just as good and get the same likes per view: they lose on topic, first line and title.

## 2. Script
55-66 seconds (over 66 s: median 1.0M; the Tea Duel's 85.7 s is too long), about 3.7 words a second, one sentence per line, `videos/<slug>/script.txt`: hook in the first 3 s (the odd act and the stakes),
the doubt (a quoted line), the stakes, a recurring funny object or line, the test, the real fact ("You see, ..."),
one simple picture a child gets, the payoff that calls back the funny object. Present tense, no line over 20 words,
every line names something to show and an emotion to act. **STOP 2:** the script. Once approved, use it word for word.

## 3. Voice and word timings
The user makes the voice (ElevenLabs, commercial rights) and saves `videos/<slug>/vo.wav` (or mp3/m4a). Then:
```
.venv\Scripts\python src\words.py videos\<slug>\vo.wav videos\<slug>\words.json --script videos\<slug>\script.txt
```
Every cut, face swap, pose change and caption is timed from `words.json`.

## 4. Storyboard
`videos/<slug>/storyboard.md`, one row per shot (14-20 shots a minute): the word it starts on, the line, the place,
who is in it, the **emotion** (face) and **pose** they act, effects, and the camera move. Places and angles change at
cuts; the camera never stops. **STOP 3:** the storyboard.

## 5. Build (in `src/`)
- `build_scene.py` - the scene: world and sky, sets, props, character rig, camera, acting, compositor, render.
- Character parts: `draw_character.py` draws the cards; `make_normals.py` bakes their dome normal maps (re-run after
  any redraw: `.venv\Scripts\python src\make_normals.py assets\char`).
- `skill/` modules:
  - lit cards (in `card_mat`): dome normals + the sun's screen side give a warm lit side, cool lavender shade, warm rim.
  - character pop (`--pop 1`, default; approved 2026-12-17): pale lavender shade, skin gain 1.6, then a character-only
    lift in the compositor after bloom (cryptomatte, `1 + 3.4 * luminance`, `--popk`) so faces read paper-white
    like the references; bold ink outline `OUTLINE = 0.024` in `draw_character.py`. `--pop 0` = the older look.
  - `shade.py` - cast shade: a character in a tree's or building's shadow goes down to its shade colour, never black.
  - `sunaim.py` - `aim_sun_dir()` puts the sun beyond the subject per shot (shadows run toward the lens);
    `cool_fill()` adds the shadowless cool fill that makes shaded walls violet (on by default, `--fill 0` to compare).
  - `poses.py` - pose library (stand, point, pointL, raise, cheer, lift, shrug, stunned, hold, thumb, wave, facepalm,
    lean, sneak), `key_pose`, `hold_pose`, `wave`, and `hold(R, prop, "L"|"R")` for props in mittens.
  - `fx.py` - `puff` (dust/smoke), `rings` (sound), `flame`, `falling` (debris/confetti), `bubbles`.
  - `models.py` - `place_model(path, height=, turn=, at=)` loads a downloaded .glb/.gltf at real size.
  - `audit.py` - the shot checker (below).
  - `camkit.py` - comparison-only camera ideas (`--cam kit`).
- **Downloaded models:** prefer CC0 (Kenney, Quaternius, Poly Haven); CC BY only with credit; never NC or ND. Put the file
  in `assets/models/`, then log it before use:
  `.venv\Scripts\python src\model_info.py assets\models\<file>.glb --log "<video>, <shot>" [--title --author --license --link]`
  It writes `assets/models/CREDITS.md` and prints the credit line for the video description. Tell the user that line.
- Emotions: each face is a drawn card swapped instantly on the word (neutral, blink, shock, nervous, happy, ... toward
  the full emoji range: laughing, crying, angry, smug, love, sleepy, sick, thinking, scared, embarrassed).

## Acting and transitions v7 (2026-12-18; Tea Duel `src/tea_duel.py`, all behind `--life 1`)
Write these into every new video; they are functions now, not one-off work.
- **Bendy arms** (Mr. Quad's "one joint, a round corner"): every arm card is an 18-row strip on a 2-bone armature
  (`arm_rig`, elbow 0.19 m below the shoulder, soft weights over 9 cm). The armature object takes the shoulder
  rotation as before; `ELBOW[pose] = (left, right)` gives each pose its bend (+ = forearm further out/up). On every
  `change()` the forearm drags 30 % of the shoulder move behind, whips 18 % past and settles (`key_elbows`, keyed
  last). A hand holding a prop in that shot keeps its arm straight (prop angles were set for straight arms); props
  in hands ride the forearm bone. New poses: add an `ELBOW` entry.
  - **No z-fighting (fixed after the v7 sample):** the two arms sit at different depths (L -0.0040, R -0.0055 in
    front of the body). Two coplanar cards that cross flicker and stripe in Cycles (the user's "fighting" glitch:
    folded arms, a hand across the chest, a forearm under the beard). Rule for any new card: never give two cards
    of one character the same depth if they can overlap on screen.
  - **Props in hands ride a pivot**, not the bone itself: `fopivR/L` is an empty on the forearm bone that starts
    exactly on the arm object, so a prop holder keeps arm-space coordinates and later nudges
    (`whisk.holder.location.z += 0.10`) still mean what they meant for the straight arm. Parenting the holder
    straight to the bone made that nudge push the whisk into the arm.
- **Walks with planted feet:** not built yet (no one walks in the Tea Duel). Needs separate foot cards; build it for
  the first story with a walk.
- **Impact (Rick's stomp, reference 14 s):** on the word, `cam_jolt(t, 0.11)` slams the view down and bounces it back
  over ~10 frames (a `CamShake` parent of the camera and its target); the stomper winds up (lift +7 cm), slams
  (−3.5 cm) and squashes (`take`); the other character squashes, hops 15–18 cm, lands with a squash, then trembles
  (`shake` on `lift` x and both arms) to the shot end; a `stomp` dust puff pops at the foot (scale 0 → 1.5 → 0 in
  0.6 s). Keys on `lift` inside the move must be set back to BEZIER (the cut pass makes `lift` CONSTANT).
- **Hero inserts (reference 51 s):** close-up props are drawn at 2x (`katana_hero`, `leaf_hero`) and used at scale 0.5
  (4000 px per metre on screen): a real katana (curve, ridge, wavy hamon, kissaki, gold habaki and tsuba, wrapped
  grip) with a thin outline, never a white stick. A falling leaf is a child of the blade card: it swings down in a
  decaying pendulum (tilting with each swing, a little higher at each end), lands on the spine on the word, rocks
  twice and rests; the blade never moves. If the camera flies close to a prop, mute its face-the-lens constraint
  and aim at a computed point on the now-fixed plane.
- **Transitions only where the story changes place or time**, never forced, each one motivated by the story:
  - *Light through* (Rick's space-window pass): fly over the subject into a window or paper screen; its glow ramps
    up (here moon-blue → dawn gold, x12 in 0.4 s); cut to the brightest part of the next place (the sky) and tilt
    down onto the action. Tea Duel 50.8 s (night tea room → sunrise bridge).
  - *Dive into an object, out of a matching one*: push along the object into a bright flat area (steel) and open
    the next shot on something of the same colour (the master's white beard), pulling back fast (0.65 s).
    Tea Duel 62.7 s (leaf on the blade → the whisper flashback).
  - *Miniature reveal* (reference: city → a model on the mayor's table): one continuous pull-back that shows the
    place was a model the characters are planning over. Use it when the story has a plan, a map or a war room.
  - Also good: a match cut on a shape (a sword in one place → the same sword in another), a sky pass for a jump in
    time (tilt up, the sky changes, tilt down), a foreground wipe.
  - The outgoing move takes ≤ 0.6 s, the incoming shot lands within ~0.7 s, and both sides are checked with
    `--at` stills (below) before any render.
- **Stills at exact moments:** `--mode stills --at 16.76,50.78,50.80,62.66` (a transition is checked on its last
  outgoing and first incoming frame).
- **Samples from several places in the video:** render each range with `--t0/--t1` into its own folder, caption each
  with `captions.py ... --start <t0>` (shifts words and voice), and join them with ffmpeg concat.

## 6. Check every shot
```
blender -b --factory-startup -P src\build_scene.py -- --fps 30 --mode stills --times <t,...> --pct 50 --samples 24 --out review\<n>
```
Every build also runs the shot checker and writes `<out>/audit.txt` (every 0.25 s): `head-cut`, `in-band` (face in the
caption band 64-77 % down), `ui-zone` (under the Shorts buttons or title), `hidden` / `body-hidden` (something between
lens and face/chest), `no-person`. Fix until it
reports 0 faults and every still matches its storyboard row. **STOP 4:** show the board and the audit. Render on OK.

After rendering frames, run the jerk checker (reads frames, so no preview video):
`.venv\Scripts\python src\skill\motion_check.py renders\<frames> [--start N --end N]` -> JERK, HARD-STOP,
HARD-START, DEAD-STILL lines and PASS / FIX. Fix every line before the final video.

## Change only what was asked (Mr. Quad's rule)
Every note from the user = the smallest edit on the last version they saw, and nothing else (no extra beats or
"helpful" extras). Never re-render the whole video for a note: re-render only the shots that changed into a NEW
folder and copy every other frame from the last render:
```
blender -b --factory-startup -P src\tea_duel.py -- --mode anim --pct 100 --samples 32 --audit 0 --shots 07a --base renders\tea_frames --out renders\tea_frames_v2
```
It refuses to write into a folder that already has frames from a full render, and never touches `--base`. Use the
same `--pct` and `--samples` as the base so the joins match, then run `motion_check` across the joins.
Versions: `_v2`, `_v3`, ... never overwrite a render or a script (back up `src/<name>_v<n>bak.py` before big edits).

**Never re-render a frame that is already done and still right.** This covers samples too: when the user asks for
the whole video after a sample, copy the sample's frames into the full-video folder first; the render loop skips
every existing frame (it is resumable) and renders only the missing ones.
When a fix touches only some frames, find them, don't guess:
```
blender -b --factory-startup -P src\tea_duel.py -- --mode check --base renders\tea_v7_frames --redo renders\tea_v7_redo.txt --audit 0 --out renders\check_v7
```
`--mode check` steps through every frame in `--base` and lists the ones the fix changes (now: a character's two
arms overlapping on screen, counting opaque pixels only, or the whisk on screen; add a test for the next kind of
fix). Copy every frame NOT in that list into a NEW folder, then run the normal `--mode anim` on the new folder: it
renders the listed frames plus any never rendered. Example (v7 glitch fix): 1,235 frames done, 346 flagged, 889
kept. The old folder is never touched.
Tell the user whenever a render starts or stops, and how many frames are done (count the files in the frames folder).

## 7. Render and finish
```
blender -b --factory-startup -P src\build_scene.py -- --fps 30 --mode anim --pct 100 --samples 32 --out renders\frames_30
.venv\Scripts\python src\captions.py renders\frames_30 videos\<slug>\words.json 30 renders\<Title>.mp4 --audio videos\<slug>\vo.wav
```
Captions: Montserrat Black (SIL OFL), lowercase, white with an ink outline, at 70 % height, one word at a time (short
words paired), popping in 0.08 s before the word. `captions.py` normalises the voice to -14 LUFS (every reference
Short measures -14.0 to -14.1; the Tea Duel was -24). Music (added by the user) about -31 LUFS, one quiet sound per
visible action. End: hold the picture about 0.6 s after the last word, no "follow for more". Render at 30 fps only (user's decision, 2026-12-17). About 2.4 s a frame on the RTX 4060 (≈1.6 h for 80 s). Watch the whole video before calling it done.

## Final render (Tea Duel engine)
```
blender -b --factory-startup -P src\tea_duel.py -- --mode anim --pct 100 --samples 32 --audit 0 --out renders\tea_frames
.venv\Scripts\python src\captions.py renders\tea_frames videos\tea-duel\words.json 30 renders\The_Tea_Duel.mp4 --audio videos\tea-duel\vo.mp3
```
Frame by frame, resumable, motion blur off on cut frames (no ghost frame). Cycles (v6): ~8 s/frame at 100 % and
12 samples on the RTX 4060; test at `--pct 40 --samples 16` (~2 s a still). ~3.5 s/frame on the RTX 4060 once lantern
lights cast no shadows and the shadow pool is 1024 MB (it was 8 s/frame with "Shadow buffer full").

Still open from Mr. Quad's list: foreground wipe and texture-doorway transitions, day-to-night time-lapse, his water
(flood / river) effects, 3D animals, inverted-hull ink on props.

## Gotchas
- Blender 4.5 slotted actions: `bpy.data.actions.new()` + `ad.action = act` binds no slot, so fcurves never play.
  Call `keyframe_insert` first (it makes the action and slot), then find the fcurve with
  `bpy_extras.anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves` and edit its points.
- Shape-key and object keys share one action in different slots, so `action.fcurves` may not list a new fcurve.
