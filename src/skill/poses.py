"""Pose library and props in hands for our cut-out rig (kit idea: POSES, card.hold).

Our rig: arms are cards that rotate about the shoulder (local Y); the head tilts on head_ctrl; the whole figure leans on
bob. A pose is (left arm, right arm, head tilt, lean) in radians. Left arm + = out/up, right arm - = out/up.
key_pose(R, t, name, F) keys a pose at t seconds (bezier, so moves between poses ease); hold_pose(R, t0, t1, name, F)
keys it twice so it holds. wave(R, t0, t1, F) waves the right hand. hold(R, prop, "R") puts a prop in a mitten.
"""
import math

POSES = {
    "stand":    (0.05, -0.05, 0.00, 0.00),
    "point":    (0.05, -1.45, 0.04, 0.03),    # right arm straight out to screen right
    "pointL":   (1.45, -0.05, -0.04, -0.03),
    "raise":    (0.95, -0.95, -0.05, 0.00),   # both arms up and out (shock)
    "cheer":    (2.60, -2.60, 0.06, 0.00),    # both arms high (joy, win)
    "lift":     (2.95, -2.95, 0.00, 0.00),    # both hands overhead (lifting something)
    "shrug":    (0.60, -0.60, 0.14, 0.00),
    "stunned":  (0.35, -0.35, -0.08, -0.02),
    "hold":     (-0.30, 0.30, 0.00, 0.00),    # hands meet in front of the waist (holding something)
    "thumb":    (0.05, -1.00, 0.06, 0.02),
    "wave":     (0.05, -2.35, 0.08, 0.02),
    "facepalm": (0.05, 2.30, 0.10, 0.03),     # right mitten over the face
    "lean":     (0.20, -0.20, 0.08, 0.10),    # attitude
    "sneak":    (-0.45, 0.45, -0.10, -0.12),
}
HAND = {"L": (-0.015, -0.012, -0.455), "R": (0.015, -0.012, -0.455)}   # mitten centre in arm-card space (m)

def key_pose(R, t, name, F):
    al, ar, tilt, lean = POSES[name]
    f = F(t)
    R["armL"].rotation_euler.y = al; R["armL"].keyframe_insert("rotation_euler", index=1, frame=f)
    R["armR"].rotation_euler.y = ar; R["armR"].keyframe_insert("rotation_euler", index=1, frame=f)
    R["head_ctrl"].rotation_euler.y = tilt; R["head_ctrl"].keyframe_insert("rotation_euler", index=1, frame=f)
    R["bob"].rotation_euler.y = lean; R["bob"].keyframe_insert("rotation_euler", index=1, frame=f)

def hold_pose(R, t0, t1, name, F):
    key_pose(R, t0, name, F); key_pose(R, t1, name, F)

def wave(R, t0, t1, F, rate=0.32, amp=0.17):
    base = POSES["wave"][1]; t, k = t0, 0
    while t <= t1:
        R["armR"].rotation_euler.y = base + (amp if k % 2 else -amp)
        R["armR"].keyframe_insert("rotation_euler", index=1, frame=F(t)); t += rate; k += 1

def hold(R, prop, hand="R"):
    """Parent a prop (its origin = the grip) to a mitten; it then follows the arm and faces the camera with the card."""
    arm = R["armL" if hand == "L" else "armR"]
    prop.parent = arm; prop.location = HAND[hand]
    return prop
