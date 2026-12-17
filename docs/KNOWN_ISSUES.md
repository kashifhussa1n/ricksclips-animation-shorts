# Known issues and next steps

- **Foreground crates and barrels can flicker** when they are very close to the lens (depth of field plus motion blur
  on thin geometry). Move them back, or raise samples for that shot.
- **Cast shade is one value per part** (head, body). A character can walk into a building's shadow, but a shadow edge
  cannot cross a face, so a fence shadow can't stripe the face.
- **The sun direction is per scene in the card shader.** `skill/sunaim.aim_sun_dir()` turns the sun per shot. The card
  shader's sun direction and the shadow twins also need turning per shot once a video has many shots.
- **The facepalm pose:** check that the mitten really covers the face on new character designs.
- **Word timing on an NVIDIA GPU** (`src/words.py --device cuda`) needs the CUDA 12 cuBLAS and cuDNN libraries. The CPU
  (the default) works everywhere.
- **More faces:** the example character has five (neutral, blink, shock, nervous, happy). Draw more toward the full
  emoji range in `src/draw_character.py`.
