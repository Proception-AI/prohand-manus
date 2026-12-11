# Mapping profile

A profile maps the 20 Manus ergonomics angles of a glove to the 20 finger joints of the hand on the same side.
The package ships a default profile. Each pair of gloves and each person is a little different. There are two ways
to make a profile for one person:

1. Run `calibrate` (recommended first step).
1. Tune a profile by hand (see [Tune by hand](#tune-by-hand)). Use this to correct a calibrated profile, too.

## Make a profile with `calibrate`

```bash
proception-hand-manus calibrate --hands both --out my_profile.toml --manus-mode remote
proception-hand-manus monitor --hands both --profile my_profile.toml --manus-mode remote
proception-hand-manus teleop --hands both --profile my_profile.toml --torque 0.3 --manus-mode remote
```

`calibrate` records about 2 s of each pose and uses the median of each glove angle. It asks for a pose again
if a glove angle moved more than 5 degrees. The poses:

1. **Open**: hand flat, fingers together, thumb next to the index finger.
1. **Fist**: fingers fully closed, thumb over the middle finger.
1. **Spread**: hand flat, fingers spread as wide as possible.
1. **Thumb**: thumb tip on the base of the little finger, other fingers flat.

It fits each joint with the formula in [How a joint is computed](#how-a-joint-is-computed). For a glove angle
`g_open` at the Open pose and `g_full` at the full pose of the joint, with the full target `t_full` (radians):

```
k           = t_full / radians(g_full - g_open)
direction   = sign(k)
calibration = |k|
offset_deg  = -g_open          (the joint reads 0 at the Open pose)
```

| Joints | Fit |
|---|---|
| index, middle, ring, pinky: mcp, pip, dip | Open reads 0. Fist reads the upper joint limit. |
| index, ring, pinky: abd | Open reads 0. Spread reads the joint limit on the side to which the base profile moves the joint. |
| middle abd | Offset only: Open reads 0. Calibration and direction from the base profile. |
| thumb abd, mcp, pip, dip | Offset only: Open reads 0. Calibration and direction from the base profile. |

- The thumb gains are tuned by hand; `calibrate` does not fit them. At the Thumb pose, it warns if the thumb abd
  stays more than 20 degrees below its upper limit. Then tune the thumb `calibration` by hand.
- If a glove angle moves less than 15 degrees between the Open pose and the full pose of a joint, that joint keeps
  all its base values, and `calibrate` prints a warning that names the side and the joint.
- `thumb_dip_gain`, `finger_dip_gate_deg` and `pinky_dip_gate_deg` stay those of the base profile. If the PIP angle
  (with the new offset) at the Fist pose does not reach the gate, the DIP joint of that finger never moves, and
  `calibrate` prints a warning. Then lower the gate.
- The base profile is the packaged profile, or `--base FILE`. With `--hands left` or `--hands right`, the other
  side is a copy of the base profile.
- The values are rounded: offsets to 0.01 degrees, calibrations to 4 decimals.

## Tune by hand

Start from your calibrated profile, or from a copy of the packaged profile:

```bash
python -c "import importlib.resources as r; print(r.files('proception_hand_manus') / 'profiles/default.toml')"
cp <that path> my_profile.toml
proception-hand-manus monitor --hands both --profile my_profile.toml --manus-mode remote
proception-hand-manus teleop --hands both --profile my_profile.toml --manus-mode remote
```

Then:

1. Run `monitor` with your profile. Keep your hand flat and open. The flexion joints (mcp, pip, dip) must read
   near 0. If not, change `offset_deg` for that joint.
1. Make a fist. A joint that does not bend enough needs a larger `calibration`. A joint that bends too early
   needs a smaller one.
1. A joint that moves the wrong way needs its `direction` changed.
1. Spread your fingers. Tune the abd column the same way.
1. Check with one hand first, at low torque: `teleop --hands right --torque 0.3 --profile my_profile.toml`.

## Format

TOML with one table per side, `[left]` and `[right]`. All keys are necessary. An unknown key, a wrong matrix shape,
a value that is not finite, or a direction that is not +1 or -1 stops the program with an error that names the key.

Each matrix has 5 rows (thumb, index, middle, ring, pinky) and 4 columns (abd, mcp, pip, dip).

| Key | Unit | Meaning |
|---|---|---|
| `offset_deg` | degrees | Added to each glove angle. |
| `calibration` | none | Gain for each joint. |
| `direction` | +1 or -1 | Sign for each joint. |
| `thumb_dip_gain` | none | Extra gain on the thumb DIP glove angle. |
| `finger_dip_gate_deg` | degrees | Index, middle and ring DIP stay at 0 until the PIP angle (with offset) reaches this value. |
| `pinky_dip_gate_deg` | degrees | The same gate for the pinky DIP. |

## How a joint is computed

For each joint:

```
joint_rad = radians(glove_deg + offset_deg) × calibration × direction
```

- The thumb abduction uses the thumb CMC spread (glove angle 0). The thumb MCP and PIP joints both use the thumb
  CMC stretch (glove angle 1). The thumb DIP uses the thumb IP stretch (glove angle 3), multiplied by
  `thumb_dip_gain`. The thumb MCP stretch (glove angle 2) is not used.
- A negative result is set to 0, except the abduction of the index, middle, ring and pinky fingers.
- The joint limits of the hand are applied after the mapping.
