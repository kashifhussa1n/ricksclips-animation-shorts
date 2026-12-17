# Camera rules

The camera lives in `src/build_scene.py`, in the "camera" section. **The camera is locked:** change its keys per story
in the storyboard, but keep the engine.

## The engine
- Bezier keys on the camera position **and** on its look-at target (an Empty with a Track To constraint). Handles are
  auto-clamped, so moves ease in and out without overshoot.
- There is one key **before 0 s** and one **after the end**, so the camera is already moving on the first frame and still
  moving on the last. A Short never opens or ends on a parked camera.
- The focal length is animated between 25 and 32 mm (on a 36 mm sensor). Push-ins combine dolly and lens.
- Depth of field is on the character's chest at f/1.8 (an Empty that follows the rig). The background is soft but readable.
- Blender motion blur is on, with shutter 0.5.
- Timing is in seconds: `F(t) = 1 + t * FPS`. The same keys give the same move at 30 or 60 fps. **Render at 30 fps.**

## The feel
- **Continuous glides that never fully stop.** In a "hold", the camera keeps drifting at about 1-3 px per frame at
  1080x1920 and never settles to zero. A dead stop reads as a slideshow.
- Big moves (swoops, orbits, push-ins) last about 0.7-1.5 s and ease out into the drift. There is no fixed rhythm:
  vary move and hold lengths with the voice.
- Cut on words, so places and angles change at cuts (14-20 shots a minute). The camera is moving on both sides of
  each cut.
- No handheld wobble, and no auto-framed shot sizes. Choose each shot by hand: close-ups, mediums, wides and
  prop inserts all appear in the references.

## Move vocabulary (what the example scene does, and what to reuse)
Times are for a 6 s shot. Keys are (time, camera position, look-at point) in `CAM_KEYS`, and focal lengths are in
`LENS_KEYS`.
- **Low creep-in** (opening, 0-2 s): the lens starts at about 0.4-0.6 m, looking slightly up at the character, and
  dollies in about 3 m while the lens goes from 25 to 27 mm. It is slow at first and builds speed.
- **Crash push** (on the shock word, about 0.45 s): it closes the last 1.3 m fast, rises to face height and zooms from 27
  to 31 mm, then eases out into a close-up.
- **Breathing hold** (about 1 s): it keeps creeping, about 0.2 m, and keeps zooming a little (31 to 32 mm). It never
  parks.
- **Whip orbit** (on the turn, about 0.7 s): it swings about 90-100° around the character at about 2.5 m, pulls the
  lens back to 26 mm and slides the look-at sideways, so the new background sweeps through.
- **Rising pull-back** (outro, about 2 s): it cranes up about 1 m and back about 1.5 m while panning to reveal the set.
  Motion blur carries it.
- **Swoop between places** (on cuts or long moves, R style): it eases up to about 50 px/frame on screen, then decays to
  about 1 px/frame over about 1 s and keeps drifting.

## Choosing moves for a storyboard
- **On the hook:** a low creep-in or a swoop that lands on the character.
- **On the shock or turn word:** a crash push or a whip orbit, starting 2-4 frames before the word.
- **Conversations:** slow lateral drifts (a parallax slide) across a two-shot. Over-the-shoulder shots creep toward
  whoever is speaking.
- **Inserts** (a prop close-up): a slow push or a slow tilt along the object.
- **Payoff:** a rising pull-back, or an orbit that ends on the reaction face.

## What the shot checker enforces (`src/skill/audit.py`, every 0.25 s)
- `head-cut`: the head is cropped by a frame edge.
- `in-band`: the face sits in the caption band, 64-77 % down the frame (the captions sit at 70 %).
- `hidden` / `body-hidden`: something stands between the lens and the face or chest.
- `no-person`: no character in frame. Allowed only for planned inserts; log them in the storyboard.

## Comparison only: `--cam kit`
`src/skill/camkit.py` holds three other camera ideas: a handheld wobble (0.18°), auto-framing to fixed shot sizes,
and rhythm rules (a 0.5-0.9 s move, then a 1.1-2.5 s near-stop hold). Measurements of the reference videos
(`REFERENCE_ANALYSIS.md`) show none of the three. The near-stop holds also read worse than continuous glides, so
`--cam kit` exists only for side-by-side tests.
