# Reference analysis

The look and motion rules come from frame-by-frame measurements of four vertical story Shorts (1080x1920, 30 fps):
two by a creator whose strengths are golden-hour lighting and tall characters ("G1", "G2"), and two by a creator
whose strengths are camera motion and acting ("R1", "R2").
**This repository contains no frames or clips from those videos.** They are other creators' copyrighted work. Only
numbers and descriptions are here.

Method: per frame pair, corners were tracked with pyramidal Lucas-Kanade (OpenCV). A RANSAC similarity transform was
fitted and converted to pixel motion at 1080x1920. The caption band was masked out. A hard cut is a frame
difference above 6x the median. Colours were measured in CIELAB, with L* for lightness and C* for chroma.

## Camera motion
| | G1 | G2 | R1 | R2 |
|---|---|---|---|---|
| frames where the camera moves > 0.3 px | 95 % | 100 % | 97 % | 97 % |
| longest still stretch | 0.27 s | 0 s | 0.67 s | 0.23 s |
| hard cuts | 1 | 9 | 17 | 0 |
| move length, median (range) | 1.07 s (0.2-6.4) | 0.73 s (0.2-3.6) | 1.13 s (0.3-4.9) | 1.07 s (0.2-5.9) |
| hold length, median | 0.35 s | 0.78 s | 0.93 s | 0.50 s |
| camera speed during holds, median | 2.4 px/f | 2.5 px/f | 1.7 px/f | 1.9 px/f |

- R2's swoops ease from about 17 px/frame up to a peak of about 54 px/frame, then decay to about 1 px/frame over
  roughly 1 s and keep drifting.
- G2 drifts steadily at 2-10 px/frame.
- **Handheld wobble:** none at a visible size. In holds, the position left over after removing a smooth (cubic) drift is
  0.7-2.0 px (median). Our own no-wobble render gives 1.75 px and a render with a 0.18° wobble gives 4.0 px. A wobble
  under about 1 px can't be ruled out, because it is the same size as the tracking noise.
- **Fixed rhythm (0.5-0.9 s move, then a 1.1-2.5 s near-stop):** no. Only 12-29 % of moves and 12-37 % of holds fall in
  those windows, and holds keep drifting instead of stopping.
- **Auto-framing (fixed shot sizes, head at a set height):** no. Shots range from extreme close-ups where a face fills
  the frame, to wides with tiny figures, to prop inserts with nobody in frame. Faces sometimes enter the 64-77 %
  caption band.

## Character "pop": why their characters stand out
| | face L* | outfit L* / C* | background around subject L* / C* | face minus background |
|---|---|---|---|---|
| G (two frames) | 98, 98 | 23/9, 47/28 | 51/20, 22/17 | +47, +76 |
| R (two frames) | 100, 98 | 70/65, 49/41 | 31/7, 48/11 | +69, +50 |
| our first samples | 67, 72 | 25/19, 18/18 | 52/23, 34/26 | +14, +38 |

- **Faces are paper-white (L* 98-100).** At most there is a thin, soft shade crescent on one edge. White against a
  mid-tone world is the strongest contrast in the frame, so the eye lands on the face first.
- **Outlines are bold and black,** about 5 % of the head's width, and never tinted by scene lighting.
- **Outfits are flat, clean colours.** In R, outfits are more saturated than the background (C* 41-65 against 7-11).
- **Backgrounds are mid-tone and soft:** depth of field, and often darker or less saturated around the subject.
- Our first samples lit the cards with a backlit key. Most of the face fell into a lavender shade and read as grey
  (L* about 70), with less contrast than the bright haze behind it. The fix is in `LOOK.md` ("Character pop").
