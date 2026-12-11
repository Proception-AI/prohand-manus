# Manus Teleoperation Examples

Command recipes and Python examples for `proception-hand-manus`. The command
line program and the Python API use the same pipeline: glove bridge, mapping
profile, joint limits, speed limit, ProHand SDK.

Every example that moves a hand needs a running driver
(`prohand-headless-ipc-host`) for each hand that you use. Run the driver from
the `driver/linux-x64/` folder (x86_64) or the `driver/linux-arm64/` folder
(aarch64) of your ProHand SDK release. Every example needs
Manus Core, except in the `integrated` mode. Manus Core runs only on Windows, so
the commands use `--manus-mode remote`: Manus Core on a Windows PC on your
network. See [Quick Start](../README.md#quick-start). Activate the environment
first (`source .venv/bin/activate`), or run the commands with `just` (for
example `just teleop --hands right --manus-mode remote`).

For the complete program, see
[examples/teleop_one_hand.py](../examples/teleop_one_hand.py). For each option,
see [USAGE.md](USAGE.md).

## Table of Contents

- [Command Recipes](#command-recipes)
  - [Monitor only](#monitor-only)
  - [One hand](#one-hand)
  - [Two hands](#two-hands)
  - [Your own profile](#your-own-profile)
  - [Low torque](#low-torque)
  - [Integrated mode](#integrated-mode)
  - [A driver over TCP](#a-driver-over-tcp)
  - [Pick a glove](#pick-a-glove)
- [The Example Program](#the-example-program)
  - [Run it](#run-it)
  - [Step by step](#step-by-step)
  - [Change it](#change-it)
- [Error Handling](#error-handling)
- [Tips](#tips)

______________________________________________________________________

## Command Recipes

### Monitor only

`monitor` reads the gloves and prints the joint targets. No hand moves, and no
driver is necessary.

```bash
proception-hand-manus monitor --hands both --manus-mode remote
proception-hand-manus monitor --hands right --profile my_profile.toml --manus-mode remote
```

### One hand

In one terminal, start the driver of the right hand from the
`driver/linux-x64/` or `driver/linux-arm64/` folder of your ProHand SDK
release:

```bash
./prohand-headless-ipc-host --serial <RIGHT_SERIAL> --node hand-right
```

Start `teleop` in a second terminal. Put your hand in a relaxed open pose, then
press Enter:

```bash
proception-hand-manus teleop --hands right --manus-mode remote
```

For the left hand, use `--node hand-left` and `--hands left`.

### Two hands

Start the two drivers from the `driver/linux-x64/` or `driver/linux-arm64/`
folder of your ProHand SDK release, each in its own terminal:

```bash
./prohand-headless-ipc-host --serial <LEFT_SERIAL> --node hand-left
./prohand-headless-ipc-host --serial <RIGHT_SERIAL> --node hand-right
```

Then:

```bash
proception-hand-manus teleop --hands both --manus-mode remote
```

### Your own profile

Make the profile, check it with no hand moving, then drive the hands at low
torque:

```bash
proception-hand-manus calibrate --hands both --out my_profile.toml --manus-mode remote
proception-hand-manus monitor --hands both --profile my_profile.toml --manus-mode remote
proception-hand-manus teleop --hands both --profile my_profile.toml --torque 0.3 --manus-mode remote
```

To fit one hand only, use `--hands right`. The left side of the profile then
keeps the packaged values. To overwrite an existing profile, add `--force`.

### Low torque

`--torque` and `--velocity-saturation` are more than 0 and at most 1. The
defaults are `0.5` and `1.0`.

```bash
proception-hand-manus teleop --hands right --torque 0.3 --manus-mode remote
proception-hand-manus teleop --hands right --torque 0.3 --velocity-saturation 0.5 --manus-mode remote
```

### Integrated mode

The integrated mode uses no Manus Core. `manus-bridge` reads the dongle on
this PC with the MANUS SDK. It needs a MANUS licence with the SDK (integrated)
feature and USB access to the dongle (the MANUS udev rule, see
[Install](../README.md#install)).

```bash
proception-hand-manus gloves --manus-mode integrated
proception-hand-manus monitor --hands both --manus-mode integrated
proception-hand-manus teleop --hands both --manus-mode integrated
```

For Manus Core on another PC on the network, use `--manus-mode remote`. The
bridge finds the Manus Core hosts on the local network. `--host-index N` selects
one of them (default `0`).

```bash
proception-hand-manus teleop --hands both --manus-mode remote --host-index 0
```

### A driver over TCP

`--left-driver` and `--right-driver` take the `--node` name of a driver, or
`HOST:PORT` of the TCP status port of a driver. The SDK defaults are
`127.0.0.1:5561` for the left hand and `127.0.0.1:5571` for the right hand.

```bash
proception-hand-manus teleop --hands right --right-driver 127.0.0.1:5571 --manus-mode remote
proception-hand-manus teleop --hands both --left-driver <HOST>:5561 --right-driver <HOST>:5571 --manus-mode remote
```

For a driver started with a different node name, give that name:

```bash
proception-hand-manus teleop --hands right --right-driver <NODE> --manus-mode remote
```

### Pick a glove

When Manus reports more than one glove on a side, give the glove ID. `gloves`
shows the IDs:

```bash
proception-hand-manus gloves --manus-mode remote
```

```text
left   glove id 123
right  glove id 456
```

```bash
proception-hand-manus teleop --hands right --right-glove 456 --manus-mode remote
proception-hand-manus teleop --hands both --left-glove 123 --right-glove 456 --manus-mode remote
```

`--left-glove` and `--right-glove` also work with `monitor` and `calibrate`.

______________________________________________________________________

## The Example Program

`examples/teleop_one_hand.py` drives the right hand from the right glove for
30 s. It uses Manus Core on a Windows PC on your network (`remote` mode, host
`0`), the packaged profile and the driver node `hand-right`.

```python
import threading

from proception_hand_manus import (
    GloveSource,
    HandLink,
    ManusMode,
    Side,
    TeleopSession,
    bridge_command,
    find_bridge,
)

bridge = find_bridge(ManusMode.REMOTE)
stop = threading.Event()
timer = threading.Timer(30.0, stop.set)
timer.daemon = True
timer.start()

command = bridge_command(bridge, ManusMode.REMOTE, host_index=0)
with GloveSource(command, sides=(Side.RIGHT,)) as gloves, HandLink(Side.RIGHT) as hand:
    session = TeleopSession(gloves, {Side.RIGHT: hand})
    session.run(stop)
```

### Run it

Start Manus Core on the Windows PC first. Then start the driver of the right
hand from the `driver/linux-x64/` or `driver/linux-arm64/` folder of your
ProHand SDK release:

```bash
./prohand-headless-ipc-host --serial <RIGHT_SERIAL> --node hand-right
```

Then, from the release folder:

```bash
just example
```

Or, in the activated environment:

```bash
python examples/teleop_one_hand.py
```

The right hand moves. Keep people and objects clear of the hand.

### Step by step

1. `find_bridge(ManusMode.REMOTE)` finds `manus-bridge`: first
   `$PROCEPTION_MANUS_BRIDGE`, then `PATH`. It raises `GloveError` if it does
   not find the bridge.
1. `threading.Timer(30.0, stop.set)` sets the `stop` event after 30 s. The
   timer is a daemon thread, so it does not keep the program open.
1. `bridge_command(...)` gives the command line that starts the bridge in
   `remote` mode, with the Manus Core host `0`.
1. `GloveSource(command, sides=(Side.RIGHT,))` runs the bridge as a child
   process and keeps the newest frame of the right glove. It drops the frames of
   the left glove, so a left glove cannot stop the session.
1. `HandLink(Side.RIGHT)` connects to the driver with the node name
   `hand-right`. When the `with` block starts, it waits for the driver, checks
   that the hand is a right hand, turns streaming on, and waits for a valid
   measured finger pose. When the `with` block ends, it turns streaming off.
1. `TeleopSession(gloves, {Side.RIGHT: hand})` uses the packaged profile.
   `session.run(stop)` runs at 50 Hz until `stop` is set. Each tick maps the
   glove angles to finger targets, clamps them to the joint limits, applies the
   speed limit and sends them to the hand. The first target starts from the
   measured finger pose.

Ctrl-C also stops the program: the `with` blocks end, and the hand turns
streaming off. The `teleop` command also ignores further Ctrl-C presses while
the hands close. This example does not.

### Change it

**Two hands.** Start both drivers, read both gloves and give both hands to the
session:

```python
with (
    GloveSource(command, sides=(Side.LEFT, Side.RIGHT)) as gloves,
    HandLink(Side.LEFT) as left,
    HandLink(Side.RIGHT) as right,
):
    session = TeleopSession(gloves, {Side.LEFT: left, Side.RIGHT: right})
    session.run(stop)
```

**Your own profile and a lower torque.** `Profile.load` rejects a bad profile
with an error that names the key. `torque` and `velocity_saturation` are more
than 0 and at most 1.

```python
from proception_hand_manus import HandSettings, Profile

profile = Profile.load("my_profile.toml")
settings = HandSettings(torque=0.3)
with GloveSource(command, sides=(Side.RIGHT,)) as gloves, HandLink(Side.RIGHT, settings=settings) as hand:
    session = TeleopSession(gloves, {Side.RIGHT: hand}, profile)
    session.run(stop)
```

**A driver over TCP.** `HandEndpoints.parse` takes a node name or `HOST:PORT`
of the TCP status port:

```python
from proception_hand_manus import HandEndpoints

endpoints = HandEndpoints.parse("127.0.0.1:5571")
with GloveSource(command, sides=(Side.RIGHT,)) as gloves, HandLink(Side.RIGHT, endpoints) as hand:
    session = TeleopSession(gloves, {Side.RIGHT: hand})
    session.run(stop)
```

**Integrated mode.** The same `manus-bridge` starts in integrated mode:

```python
bridge = find_bridge(ManusMode.INTEGRATED)
command = bridge_command(bridge, ManusMode.INTEGRATED, host_index=0)
```

**Pick a glove.** `glove_ids` selects one glove for a side. `list_gloves` gives
the IDs:

```python
from proception_hand_manus import list_gloves

for glove in list_gloves(bridge, ManusMode.REMOTE, host_index=0):
    print(glove.side.value, glove.glove_id)

with GloveSource(command, {Side.RIGHT: 456}, sides=(Side.RIGHT,)) as gloves, HandLink(Side.RIGHT) as hand:
    session = TeleopSession(gloves, {Side.RIGHT: hand})
    session.run(stop)
```

______________________________________________________________________

## Error Handling

A glove or hand error ends `session.run`. The `with` blocks then close the
hand, and the hand turns streaming off.

```python
from proception_hand_manus import GloveError, HandError

try:
    with GloveSource(command, sides=(Side.RIGHT,)) as gloves, HandLink(Side.RIGHT) as hand:
        TeleopSession(gloves, {Side.RIGHT: hand}).run(stop)
except GloveError as error:
    print("glove:", error)
except HandError as error:
    print("hand:", error)
```

| Error | When |
|---|---|
| `GloveError` | The bridge is missing, stopped, lost Manus, or sent bad data; or a picked glove sends nothing while other gloves of that side do. |
| `HandError` | A driver is missing or silent, the hand side is wrong, the hand reports no measured pose, the hand is in thermal lockdown or left streaming mode, or an SDK call failed. |
| `ValueError` | A bad argument, a bad profile, or bad calibration pose data. |

______________________________________________________________________

## Tips

- Check a new profile with `monitor` before `teleop`.
- Start with one hand and `--torque 0.3`.
- Keep the command rate at 50 Hz: the hand applies targets at 50 Hz.
- Give `GloveSource` only the sides that you use, so a glove on the other side
  cannot stop the session.
- Use `HandLink` in a `with` block, so that the hand turns streaming off at the
  end.

For more problems and fixes, see
[Troubleshooting](USAGE.md#troubleshooting). For the full Python API, see
[API.md](API.md).
