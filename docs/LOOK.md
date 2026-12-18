> **Update:** the current default look is Cycles (see `SKILL.md`, section "Look v6"). The EEVEE recipe below is still available with `--look v5`.

# Look recipe

The target is a warm golden-hour 3D world, soft and slightly hazy, with flat, bold 2D characters that read instantly on
top of it. All values are in `src/build_scene.py` unless noted.

## Render and colour
- EEVEE (Blender 4.5), with screen-space ray tracing (max roughness 0.6), fast GI, AO, ray-traced soft shadows and
  volumetric shadows.
- AgX view transform with the "Punchy" look, exposure 0.
- Compositor: bloom (glare, threshold 1.1, strength 0.55, mix -0.55), then saturation 1.1.
- Motion blur with shutter 0.5. 1080x1920, 30 fps, 32 samples for finals and 24 for review stills.

## Light
- **The sun sits low and beyond the subject,** so shadows run toward the lens: energy 6, colour `#FFC488`, angular size
  0.9°. `skill/sunaim.aim_sun_dir()` turns it per shot.
- **A cool fill** (`skill/sunaim.cool_fill`) is a shadowless blue-violet sun from the far side, at about 1/6 of the key.
  It turns shaded walls violet instead of grey.
- **Sky:** a warm gradient with a sun glow (a power-18 lobe toward the sun).
- **Haze:** a volume box rather than a world volume, because in EEVEE a world volume swallows the sky. Density 0.0028,
  colour `#FFE2C4`, anisotropy 0.55, so light scatters forward toward the sun.

## World materials
- Wet flagstone floor: a colour per slab, thin grout, big glossy puddles, and a planar reflection probe over the
  plaza.
- Plaster walls in warm pastels (rose, sand, sky), dark wood, lit windows, bunting, trees in autumn colours, and
  scattered leaves.
- Every colour stays mid-tone. Nothing in the set should be as bright as a character's face.

## Character cards
- Each part (head, body, arms, faces) is a PNG card drawn by `src/draw_character.py`, with a near-black ink outline.
- `src/make_normals.py` bakes a soft "dome" normal map from each card's alpha.
- `card_mat()` lights the card in the shader rather than with scene lights. The sun direction projected onto the card
  plane picks the lit side. The far side falls into a cool lavender shade, and a warm bounce rim lights the shaded
  edge. The values are in `CARD_LIT`.
- **Cast shade** (`skill/shade.py`): when a character walks into a building's or tree's shadow, its cards drop to a
  fixed shade floor, never to black.
- A hidden "shadow twin" of each card casts the character's shadow onto the floor.

## Character pop (why the characters must out-shine the set)
Measured on the reference Shorts (`REFERENCE_ANALYSIS.md`):
- **Faces are paper-white,** L* 98-100. Shading is at most a thin soft crescent on one edge, never a grey face.
- **Outlines are bold and black,** about 5 % of the head's width.
- **Outfits are flat and clean,** at least as saturated as the background behind them.
- **The face is the brightest thing near the subject.** Backgrounds are mid-tone and softened by depth of field.

How the kit gets there (`--pop 1`, on by default; `--pop 0` gives the older, flatter-lit look for comparison):
1. **Lighter card shading.** `CARD_LIT` gets a pale lavender shade (0.74, 0.74, 0.88), with most of each part on
   the key side (ramp 0.02-0.50). Skin gain is 1.6 and clothes gain 1.35. The cast-shade floor keeps its darker value.
2. **A character-only lift in the compositor, after bloom.** A cryptomatte of the character's cards selects its pixels,
   anti-aliased through depth of field and motion blur. Those pixels are scaled by `1 + POP_K * luminance`, with
   `POP_K` 3.4 (`--popk` to tune). AgX squeezes whites, so a face needs about 8x linear to read white. The lift puts
   bright skin at paper-white, moves the coat's mid colours a little, and leaves the black ink alone. It comes after the
   bloom, so faces never glow, and the floor's reflections are untouched.
3. **A bold outline.** `OUTLINE = 0.024` m in `src/draw_character.py`, about 5 % of the head's width. Re-run
   `make_normals.py` after redrawing.

Result on the example: the face rises from L* 64 to 93-94, and the background is left untouched.

## Captions
Montserrat Black, lowercase, 78 px (never over 80 px), white with a 9 px ink outline and a soft drop shadow, centred at 70 % of the frame height.
Each caption shows one word, and words of three letters or fewer pair with the next. A caption appears 0.08 s before
its word, pops in 0.82 -> 1.025 -> 1.0 over 0.12 s, and holds until the next one. The shot checker keeps faces out of
the 64-77 % band.
