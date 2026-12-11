# Usage

This guide gives each command and option of `proception-hand-manus`, how to
make a mapping profile for one person, the safety behaviour, privacy and
troubleshooting. To install the package, see [Install](../README.md#install).

## Contents

- [Run a command](#run-a-command)
- [Commands](#commands)
- [Options](#options)
- [Output of monitor](#output-of-monitor)
- [Calibrate for each person](#calibrate-for-each-person)
- [Glove bridge programs](#glove-bridge-programs)
- [Safety](#safety)
- [Privacy](#privacy)
- [Use it from Python](#use-it-from-python)
- [Troubleshooting](#troubleshooting)

______________________________________________________________________

## Run a command

Activate the environment in each new terminal, then run the command:

```bash
source .venv/bin/activate
proception-hand-manus gloves --manus-mode remote
```

Or use the justfile in the release folder. The justfile puts
`$PROHAND_MANUS_VENV/bin` (default `.venv/bin` in the release folder) on
`PATH`, so you do not activate the environment. All arguments go to the
command:

```bash
just gloves --manus-mode remote
just monitor --hands both --manus-mode remote
just calibrate --hands both --manus-mode remote
just teleop --hands both --manus-mode remote
```

If you installed into another environment (`PROHAND_MANUS_VENV` or
`--venv DIR`), use its `bin/activate`. With `just`, set `PROHAND_MANUS_VENV` to
that folder for each `just` command. A relative `PROHAND_MANUS_VENV` is
relative to the release folder.

The command line is:

```text
proception-hand-manus [-v] [--version] COMMAND [OPTIONS]
```

Each command prints `Powered by Manus` to stderr when it starts.

______________________________________________________________________

## Commands

| Command | What it does |
|---|---|
| `proception-hand-manus gloves` | Lists the gloves that Manus reports, with their side and ID. |
| `proception-hand-manus monitor --hands left\|right\|both` | Prints the joint targets (degrees) two times each second. No hand moves. |
| `proception-hand-manus teleop --hands left\|right\|both` | Drives the hands. |
| `proception-hand-manus calibrate --hands left\|right\|both` | Makes a mapping profile for one person from 4 held poses. No hand moves. |

Manus Core runs only on Windows, and this package runs only on Linux. So give
each command `--manus-mode remote` (Manus Core on a Windows PC on your network)
or `--manus-mode integrated` (no Manus Core).

______________________________________________________________________

## Options

### Options before the command

| Option | Default | Meaning |
|---|---|---|
| `-v`, `--verbose` | off | Prints debug logs. In `teleop`, prints the targets once per second. |
| `--version` | | Prints the version, then exits. |
| `-h`, `--help` | | Prints the help, then exits. After a command, it prints the help of that command. |

Put these options before the command, for example:

```bash
proception-hand-manus -v teleop --hands both --manus-mode remote
```

### Options for all commands

| Option | Default | Meaning |
|---|---|---|
| `--manus-mode local\|remote\|integrated` | `local` | `local`: Manus Core on the same PC. Manus Core runs only on Windows. `remote`: Manus Core on a Windows PC on the network. `integrated`: no Manus Core; the bridge reads the dongle on this PC. On Linux, give `--manus-mode remote` or `--manus-mode integrated`. |
| `--host-index N` | `0` | In `local` and `remote` mode, which Manus Core host to use. |
| `--bridge PATH` | from `PATH` | The bridge program. See [Glove bridge programs](#glove-bridge-programs). |

### Options for `monitor`, `teleop` and `calibrate`

| Option | Default | Meaning |
|---|---|---|
| `--hands left\|right\|both` | `both` for `monitor`. No default for `teleop` and `calibrate`: give it. | The hands to use. |
| `--left-glove ID`, `--right-glove ID` | the only glove of that side | Use this glove. Necessary when Manus reports more than one glove on a side; `gloves` shows the IDs. |

### Options for `monitor` and `teleop`

| Option | Default | Meaning |
|---|---|---|
| `--profile FILE` | packaged profile | Glove-to-hand mapping profile, TOML. See [PROFILE.md](PROFILE.md). |

### Options for `teleop`

| Option | Default | Meaning |
|---|---|---|
| `--left-driver`, `--right-driver` | `hand-left`, `hand-right` | Each hand driver: its `--node` name, or `HOST:PORT` of its TCP status port (SDK defaults: `127.0.0.1:5561` left, `127.0.0.1:5571` right). |
| `--rate-hz` | `50` | Command rate, 1 to 200. The hand applies targets at 50 Hz. |
| `--torque` | `0.5` | Finger torque, more than 0 and at most 1. |
| `--velocity-saturation` | `1.0` | Finger speed cap, more than 0 and at most 1. |
| `--yes` | off | Starts at once, with no Enter prompt. Necessary when stdin is not a terminal. |

For a driver on TCP, the command port is the status port + 1, the hand
streaming port is + 2, and the wrist streaming port is + 3.

### Options for `calibrate`

`calibrate` needs a terminal, because it waits for Enter at each pose.

| Option | Default | Meaning |
|---|---|---|
| `--out FILE` | `my_profile.toml` | The profile file to write, not a folder. An existing file is not overwritten. |
| `--force` | off | Overwrite `--out` if it exists. |
| `--base FILE` | packaged profile | The profile that gives the values that are not fitted, and the side that is not calibrated. |

______________________________________________________________________

## Output of monitor

`monitor` prints one line for each side, two times each second. A line shows
the age of the newest glove frame in milliseconds and the 20 joint targets in
degrees, after the joint limits. The order of the targets is thumb, index,
middle, ring, pinky; for each finger abd, mcp, pip, dip (see
[API.md](API.md)). A side with no glove data shows `no data`.

______________________________________________________________________

## Calibrate for each person

Each hand and each pair of gloves is a little different. `calibrate` makes a
mapping profile for one person. No hand moves: it reads the gloves only.

```bash
proception-hand-manus calibrate --hands both --out my_profile.toml --manus-mode remote
```

It shows the poses first. For each pose, press Enter, make the pose with the
gloved hands, and keep still until you see `done` (about 3 s). If a hand moves,
it tells you which hand and asks for the pose again.

1. **Open**: hand flat, fingers together, thumb next to the index finger.
1. **Fist**: fingers fully closed, thumb over the middle finger.
1. **Spread**: hand flat, fingers spread as wide as possible.
1. **Thumb**: thumb tip on the base of the little finger, other fingers flat.

Then it writes the profile, prints the values of each joint and the next
commands:

```bash
proception-hand-manus monitor --hands both --profile my_profile.toml --manus-mode remote
proception-hand-manus teleop --hands both --profile my_profile.toml --torque 0.3 --manus-mode remote
```

Read the warnings. A warning names the side and the joint, for example a joint
that moved too little (it keeps the packaged values) or a DIP joint that cannot
move. Ctrl-C stops `calibrate` and writes no file.

To fit one hand, use `--hands left` or `--hands right`; the other side of the
profile keeps the packaged values.

See [PROFILE.md](PROFILE.md) for what is fitted and how to tune by hand.

______________________________________________________________________

## Glove bridge programs

The commands start the glove bridge `manus-bridge` as a child process. One
bridge serves all modes: the package gives it `--mode local`, `--mode remote`
or `--mode integrated`.

The package finds the bridge in this order:

1. `--bridge PATH`.
1. The environment variable `PROCEPTION_MANUS_BRIDGE`: the path of
   `manus-bridge`.
1. `PATH`.

`install.sh` links the bridge of this platform (`linux-x64` or `linux-arm64`)
into the virtual environment. To build the bridge yourself, see
[bridge/README.md](../bridge/README.md).

______________________________________________________________________

## Safety

- Keep people and objects clear of the hands when a hand can move (`teleop`).
- Start with one hand and a low torque, for example `--torque 0.3`. Check a new
  profile with `monitor` first.
- To stop, press Ctrl-C. If a hand does not stop, turn off the power of the
  hand.

### Safety behaviour

- **Joint limits.** Every target is clamped to the joint limits of the hand.
- **Speed limit.** No target moves faster than 4 rad/s. The first target starts
  from the measured finger pose of the hand, so the hand does not jump at start
  or when a glove comes back after a dropout.
- **Glove dropout.** When a glove sends no data for 100 ms, its hand holds its
  last target. When the data comes back, the hand moves back to the glove pose
  at the speed limit.
- **Driver checks.** At start, the package checks that each driver serves a
  hand of the correct side and that the hand reports a valid measured finger
  pose. It stops when a driver is silent for 500 ms, a hand reports thermal
  lockdown, or a hand leaves streaming mode.
- **Bridge failure.** If the glove bridge stops or loses Manus Core,
  teleoperation stops.
- **Stop.** Ctrl-C or SIGTERM stops the loop, or the start while the hands
  open, and turns streaming off. Further Ctrl-C presses and SIGTERM signals are
  ignored until the hands are closed.

______________________________________________________________________

## Privacy

This package collects no data. It sends glove and hand data only between its
own programs (`manus-bridge` and `proception-hand-manus`), Manus Core and the
hand drivers that you select. It sends no data to other places. `calibrate`
writes the profile only to the file that you give. Manus Core and the Manus SDK
are Manus software: for their data use, see the Manus licence and the Manus
privacy policy.

______________________________________________________________________

## Use it from Python

See [API.md](API.md) for the Python API, [EXAMPLES.md](EXAMPLES.md) for
examples, and [examples/teleop_one_hand.py](../examples/teleop_one_hand.py) for
a complete program.

______________________________________________________________________

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| `cannot find manus-bridge on PATH` | Run `./install.sh` and activate the environment, or use `just`. Or set `PROCEPTION_MANUS_BRIDGE` to the path of `manus-bridge`. If you build the bridge yourself, add it to `PATH`. |
| `install.sh`: `manus-bridge: cannot start, missing ...` | The bridge cannot find the libraries that the message names. For `libManusSDK.so`, run `./install.sh` again with `--manus-sdk <the MANUS SDK archive>`. Install other libraries with apt, for example `sudo apt install libusb-1.0-0 libudev1 libzmq5 zlib1g libgomp1 libcurl4` (`libcurl4t64` on Ubuntu 24.04). |
| `install.sh`: `manus-bridge: cannot start, LIBRARY needs GLIBC_...` (or `GLIBCXX_...`) | The library that the message names needs a newer glibc or libstdc++ than the system has. The release bridges need only glibc. [INDEX.md](../INDEX.md) gives the minimum glibc of the release bridges and of the MANUS library. The MANUS SDK library comes from MANUS. Use Ubuntu 22.04 or 24.04. A bridge that you build yourself runs on the OS version where you build it, or a newer one. See [bridge/README.md](../bridge/README.md). |
| `... (prohand_sdk) is not installed or cannot load` | `teleop` needs the ProHand SDK. Run `./install.sh` again with `--prohand-sdk <prohand-sdk-release>`. See [Install](../README.md#install). |
| `no status from the left hand driver` | Start the driver of the left hand: in `driver/linux-x64/` (x86_64) or `driver/linux-arm64/` (aarch64) of your ProHand SDK release, run `./prohand-headless-ipc-host --serial <LEFT_SERIAL> --node hand-left`. Or give the correct `--left-driver`. |
| `the hand on the left driver is not a left hand` | The `--serial` values of the two drivers are swapped. |
| `the left hand reports no valid measured finger pose` | Update the hand firmware and the ProHand SDK. |
| `glove bridge stopped with exit code ...` | Read the bridge log above the error. Usually Manus Core is not running, or the licence dongle is missing. |
| A finger bends the wrong way or not far enough | Run `calibrate` for that person, or tune the profile. See [PROFILE.md](PROFILE.md). |
| `calibrate`: `... hand was not still` | Hold the pose until you see `done`. A glove angle moved more than 5 degrees. |
| `monitor` shows `no data` for one side | That glove is off, not paired, or not calibrated in Manus Core. |
| `Manus reports more than one left glove` | Manus serves more than one pair. Pick a glove with `--left-glove ID` (and `--right-glove ID`). |
