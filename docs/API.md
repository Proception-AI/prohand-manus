# Python API

Import everything from `proception_hand_manus`. Angles are in radians unless a name ends in `_deg`.
Finger joints use the Proception Hand SDK order, 20 values:

| Index | Joints |
|---|---|
| 0–3 | thumb: abd, mcp, pip, dip |
| 4–7 | index: abd, mcp, pip, dip |
| 8–11 | middle: abd, mcp, pip, dip |
| 12–15 | ring: abd, mcp, pip, dip |
| 16–19 | pinky: abd, mcp, pip, dip |

`JOINT_NAMES` holds these names. `JOINT_COUNT` is 20.

## Pipeline

```
GloveSource.latest(side) → retarget(frame.ergonomics_deg, profile.for_side(side))
  → limits_for(side).clamp(...) → speed limit → HandLink.send(...)
```

`TeleopSession` runs this pipeline for each side at a fixed rate.

## Gloves

### `ManusMode`

`LOCAL` (Manus Core on this PC; Manus Core runs on Windows only, so not on Linux), `REMOTE` (Manus Core on a Windows PC on the network), `INTEGRATED` (no Manus Core).

### `find_bridge(mode, explicit_path=None) -> Path`

Finds the bridge program `manus-bridge`: `explicit_path`, then `$PROCEPTION_MANUS_BRIDGE`, then `PATH`.
All modes use the same bridge.

### `bridge_command(bridge, mode, host_index) -> list[str]`

The command line that starts the bridge.

### `GloveSource(command, glove_ids=None, sides=tuple(Side))`

Runs the bridge as a child process. Use it as a context manager.

- `sides`: the sides to read. Frames of other sides are dropped. Give only the sides that you use, so a
  glove on the other side cannot stop the session.
- `glove_ids`: `{Side: glove_id}` picks one glove for a side. A side without a pick accepts one glove only:
  when Manus reports a second glove on that side, `check()` raises `GloveError` with the IDs.
  `list_gloves` gives the IDs.

| Member | Meaning |
|---|---|
| `latest(side) -> GloveFrame \| None` | Newest frame of that glove, or `None` before the first one. |
| `connected: bool` | True while the bridge is connected to Manus. |
| `check()` | Raises `GloveError` if the bridge stopped or sent bad data, if a side has two gloves and no pick, or if a picked glove sends no data for 2 s while other gloves of that side do. |

### `GloveFrame`

`side`, `glove_id`, `ergonomics_deg` (20 Manus ergonomics angles, degrees), `received_ns` (`time.monotonic_ns()` at arrival).

### `list_gloves(bridge, mode, host_index) -> list[GloveInfo]`

The gloves that Manus reports (`side`, `glove_id`).

## Mapping

### `Profile`

The glove-to-hand mapping for both sides. `Profile.default()` loads the packaged profile.
`Profile.load(path)` loads a TOML file and rejects any bad value with a clear error.
`profile.for_side(side)` returns the `SideProfile` of one side. See [PROFILE.md](PROFILE.md).

### `retarget(ergonomics_deg, side_profile) -> tuple[float, ...]`

Maps 20 Manus ergonomics angles (degrees) to 20 finger joint targets (radians). It does not apply joint limits.

### `limits_for(side) -> JointLimits`

The joint limits of one hand. `JointLimits.clamp(angles_rad)` clamps 20 angles into `[lower_rad, upper_rad]`.

## Calibration

### `CalibrationPose`

`OPEN`, `FIST`, `SPREAD`, `THUMB`, in the order a person holds them. `label` is the name for people (`Open`),
`instruction` says what to do.

### `PoseReading.from_frames(frames) -> PoseReading`

Summarizes the frames of one glove during one held pose (each frame: 20 glove angles in degrees).
`median_deg` is the median of each angle. `spread_deg` is the largest range (max - min) of one angle, and
`widest_angle` names it. `still` is true when `spread_deg` is 5 degrees or less.

### `fit_profile(poses, base) -> CalibrationResult`

Fits a profile from the median glove angles of each pose: `poses[side][pose]` holds 20 angles (degrees) for
one or both sides; each given side needs all four poses. `base` is a `Profile`. It gives the values that are not
fitted and the side that has no poses. The fit is described in [PROFILE.md](PROFILE.md). Raises `ValueError` on a
missing pose or a bad angle.

`CalibrationResult` has `profile` (the fitted `Profile`), `joints` (a `JointFit` for each joint of each calibrated
side: `side`, `joint`, `method`, `offset_deg`, `calibration`, `direction`) and `warnings` (text for the person).
`FitMethod` is `TWO_POINT` (`"fit"`), `OFFSET` (`"offset"`) or `BASE` (`"base"`, the glove moved too little).

### `Profile.to_toml(comment="") -> str`

The profile as TOML in the format of the packaged profile. `Profile.load` reads it back equal.
Each line of `comment` becomes a `#` line at the top.

```python
from pathlib import Path

from proception_hand_manus import Profile, Side, fit_profile

result = fit_profile({Side.RIGHT: right_poses}, Profile.default())
for warning in result.warnings:
    print(warning)
Path("my_profile.toml").write_text(result.profile.to_toml())
```

## Hands

### `HandEndpoints.for_node(node)`

The four endpoints of a driver started with `--node <node>`. `default_node(side)` is `hand-left` or `hand-right`.

### `HandEndpoints.for_tcp(host, status_port)` and `HandEndpoints.parse(text)`

A driver that serves TCP: status on `status_port`, command on `+1`, hand streaming on `+2`, wrist streaming on `+3`.
`parse` takes a node name or `HOST:PORT`.

### `HandSettings(torque=0.5, velocity_saturation=1.0, heartbeat_timeout_s=0.5, connect_timeout_s=5.0, stream_connect_s=2.2)`

`torque` and `velocity_saturation` are normalized: more than 0 and at most 1.
`stream_connect_s` is how long `open()` waits after it creates the SDK client: the SDK connects its
hand-streaming socket about 2 s after that, and targets sent before are lost.

### `HandLink(side, endpoints=None, settings=None)`

One hand. Use it as a context manager.

| Member | Meaning |
|---|---|
| `open()` | Waits for the driver, checks that the hand is on `side`, turns streaming on, and waits for a valid measured finger pose. Raises `HandError`; streaming is then off. |
| `send(angles_rad)` | Sends 20 finger targets. |
| `observed_rad()` | Newest valid measured finger angles, or `None`. |
| `check()` | Raises `HandError` if the driver is silent, the hand is in thermal lockdown, or the hand left streaming mode. |
| `close()` | Turns streaming off and disconnects. |

## Session

### `SessionSettings(rate_hz=50.0, hold_after_s=0.1, max_joint_speed_rad_s=4.0)`

A glove frame older than `hold_after_s` is stale; its hand holds the last target.
`max_joint_speed_rad_s` caps how fast any target moves.

### `TeleopSession(gloves, hands, profile=None, settings=None)`

`hands` maps each `Side` to a `HandLink` (or any object with `send`, `observed_rad` and `check`).
The first target of each hand starts from `observed_rad()` and moves at the speed limit. A hand object
that returns no measured pose starts at the glove pose.

| Member | Meaning |
|---|---|
| `run(stop=None, on_tick=None)` | Runs at `rate_hz` until the `threading.Event` `stop` is set. A glove or hand error ends it. |
| `tick(now_ns=None) -> dict[Side, SideTick]` | Runs one step. Use it to drive the loop yourself, and call it at `rate_hz`: each tick moves a target by at most `max_joint_speed_rad_s / rate_hz`. |

`SideTick.state` is `WAITING` (no glove data yet, nothing sent), `FOLLOWING`, or `HOLDING` (stale glove data, last target sent again).
`SideTick.target_rad` is the target that was sent.

## Errors

| Error | When |
|---|---|
| `GloveError` | The bridge is missing, stopped, lost Manus, or sent bad data; or a picked glove sends nothing while other gloves of that side do. |
| `HandError` | A driver is missing or silent, the hand side is wrong, the hand reports no measured pose, the hand is in thermal lockdown or left streaming mode, or an SDK call failed. |
| `ValueError` | A bad argument, a bad profile, or bad calibration pose data. |
