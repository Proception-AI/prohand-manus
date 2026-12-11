# Manus Teleoperation for ProHand Gen2 Power

Powered by Manus.

**Current Version**: 2.0.0.0 on the `gen2` product line
(branch `release/gen2`, tag `gen2/2.0.0.0`), built against ProHand SDK
2.0.6.0 and MANUS SDK 3.2.1.

This package drives one or two ProHand Gen2 Power hands with Manus gloves.
Each glove drives the hand of the same side. The package moves the 20 finger
joints. The wrist stays where it is.

The package has a command line program, `proception-hand-manus`, and a Python
API. A glove bridge reads the gloves with the MANUS SDK. The ProHand SDK sends
the finger targets to the hand driver.

## Architecture

![Manus teleoperation architecture](docs/architecture.svg)

```
┌────────┐    ┌────────┐    ┌───────────────────────┐    ┌─────────────────────────┐
│ MANUS  │───►│ MANUS  │───►│ Manus Core on Windows │───►│ manus-bridge            │
│ gloves │    │ dongle │    │ (remote mode), or the │    │ (remote or integrated)  │
└────────┘    └────────┘    │ integrated mode       │    └────────────┬────────────┘
                            └───────────────────────┘                 │ JSON lines
                                                                      ▼
┌────────────┐  USB  ┌───────────────────────────┐  ZMQ  ┌─────────────────────────┐
│ ProHand    │◄──────│ prohand-headless-ipc-host │◄──────│ proception-hand-manus   │
│ Gen2 Power │       │ (driver)                  │       │ retarget, joint limits, │
└────────────┘       └───────────────────────────┘       │ speed limit, 50 Hz loop │
                                                         │ uses prohand_sdk        │
                                                         └─────────────────────────┘
```

The glove bridge reads the Manus ergonomics data of each glove. It gets the
data from Manus Core on a Windows PC on your network (`remote` mode), or from
the dongle on this PC with no Manus Core (`integrated` mode). Manus Core runs
on Windows only, so the `local` mode (Manus Core on this PC) does not work on
Linux. One bridge program, `manus-bridge`, serves all modes. The bridge writes
the glove data to its standard output as JSON lines.

`proception-hand-manus` runs the bridge as a child process. For each side, at
50 Hz, it maps the 20 glove angles to 20 finger joint targets with a mapping
profile, clamps the targets to the joint limits of the hand, and limits the
speed of each target. The ProHand SDK (`prohand_sdk`) sends the targets over
ZeroMQ to the hand driver, `prohand-headless-ipc-host`. There is one driver for
each hand. The driver sends the targets to the hand over USB.

## Repository Layout

```
prohand-manus/
├── README.md              This file
├── INDEX.md               Release information
├── MANIFEST.txt           Checksums and file details
├── CHANGELOG.md           Version history
├── CONTRIBUTING.md        Contribution guidelines
├── SECURITY.md            Security policy
├── LICENSE                Which license covers which part
├── THIRD_PARTY_NOTICES.md Third-party components
├── justfile               Commands: install, check, gloves, monitor, calibrate, teleop, example
├── install.sh             Installer (virtual environment, package, glove bridge, ProHand SDK)
├── python/                Python package proception-hand-manus (wheel, pyproject.toml, src/, LICENSE)
├── bridge/                Glove bridge source (C++), README.md, NOTICE, LICENSE
│   ├── linux-x64/         x86_64: bin/manus-bridge, lib/ (for the MANUS library), manus-sdk.env, README.md, VERSION, PLATFORM
│   └── linux-arm64/       aarch64 (ARM64): the same files
├── docs/                  USAGE.md, API.md, PROFILE.md, EXAMPLES.md, architecture.svg, LICENSE (CC BY 4.0)
└── examples/              Example programs, README.md, LICENSE (MIT)
```

The MANUS SDK is not in this release. You download it from MANUS (see
[Install](#install), step 1). `install.sh` copies the MANUS library for this
PC from it into `bridge/linux-x64/lib/` (x86_64) or `bridge/linux-arm64/lib/`
(aarch64).

## Requirements

| Item | Version |
|---|---|
| OS | Ubuntu 22.04 or 24.04, on x86_64 or aarch64 (ARM64) |
| Python | 3.10 or later, with the `venv` module (`python3-venv`; the installer installs it when it is missing) |
| ProHand SDK | ProHand SDK 2.0.6.0 or later: the Python package `prohand_sdk` and the `prohand-headless-ipc-host` driver from your ProHand SDK release. `install.sh --prohand-sdk` installs the Python package |
| Manus | Gloves, dongle, a MANUS account and a MANUS licence key with the SDK and Linux features. `remote` mode: Manus Core on a Windows PC on your network (Manus Core runs on Windows only). `integrated` mode (no Manus Core): the dongle on this PC, a licence that also has the SDK (integrated) feature, and USB access to the dongle (the udev rule in the MANUS Linux guide, https://docs.manus-meta.com/3.2.1/Plugins/SDK/Linux/) |
| MANUS SDK | MANUS SDK 3.2.1, which you download from MANUS ([Install](#install), step 1). It is not in this release |
| System libraries | `libzmq5`, `libusb-1.0-0`, `libudev1`, `zlib1g`, `libgomp1` and `libcurl4` (`libcurl4t64` on Ubuntu 24.04); the installer installs them when they are missing |
| Internet access | To download the MANUS SDK and the system packages. `install.sh` needs it on Python 3.10 (pip gets `tomli` from the package index) and with `--prohand-sdk` (pip gets the build tools of the ProHand SDK from the package index). On Python 3.11 or later and without `--prohand-sdk`, `install.sh` needs no internet access |
| `just` | Optional. Only for the justfile commands |
| Build tools (only to build the bridge) | CMake 3.16+, a C++17 compiler (see [bridge/README.md](bridge/README.md)) |

## Install

### 1. Download the MANUS SDK

The MANUS SDK is not in this release. MANUS gives it to you under the MANUS
Software License Agreement. This release is built and tested with MANUS SDK
3.2.1. Use this version.

Open the MANUS download page of version 3.2.1:
https://docs.manus-meta.com/3.2.1/Resources/. Download the Linux SDK file `MANUS_Core_3.2.1_SDK_Linux.tar.gz`. You do
not unpack it: the installer reads it.

### 2. Run the installer

Run `install.sh` from the release folder. Give the MANUS SDK archive that you
downloaded and the folder of your ProHand SDK release:

```bash
./install.sh --manus-sdk <MANUS_Core_3.2.1_SDK_Linux.tar.gz> --prohand-sdk <prohand-sdk-release>
```

The installer:

- installs the system packages that are missing, with `sudo apt install`
  (it asks for your password): `python3-venv`, `libzmq5`, `libusb-1.0-0`,
  `libudev1`, `zlib1g`, `libgomp1` and `libcurl4` (`libcurl4t64` on Ubuntu
  24.04);
- checks the SHA-256 of the MANUS SDK archive. If the archive is not
  `MANUS_Core_3.2.1_SDK_Linux.tar.gz` (c2bafd19824ecb458d34e2f559fbd51dd1c7118288c75c24ec5163d6b4135f46), it stops and changes
  nothing;
- finds the platform of this PC with `uname -m`: `linux-x64` on x86_64,
  `linux-arm64` on aarch64. On a different machine, it stops. It copies the
  MANUS library of this platform from the archive to
  `bridge/<platform>/lib/libManusSDK.so`;
- makes the virtual environment `.venv` in the release folder. For another
  environment, set `PROHAND_MANUS_VENV` to its folder, or give `--venv DIR`
  (`--venv` has priority). A relative `PROHAND_MANUS_VENV` is relative to the
  release folder;
- installs the Python package from the wheel in `python/`. It always replaces
  an installed `proception-hand-manus`, also of the same version. pip needs no
  build tool. On Python 3.10, pip gets `tomli` from the package index. More
  than one wheel in `python/` is an error;
- links `manus-bridge` of this platform into the environment, so that it is
  on its `PATH`;
- installs the ProHand SDK from
  `<prohand-sdk-release>/sdk/prohand_sdk/python` into the environment, as an
  editable install (`pip install -e`): the SDK finds its native library in its
  release folder, so keep that folder. pip gets the SDK build tools from the
  package index;
- checks the status: the package, the bridge and the ProHand SDK. If the
  bridge cannot start, it tells you all the causes: a missing MANUS library
  (run the installer again with `--manus-sdk`), missing system libraries
  (install them with apt), or a library that needs a newer glibc or libstdc++
  than the system has (a `GLIBC` version error). The bridge needs glibc
  2.28 or later. Such an error names the library that needs the
  newer version.

Without `--prohand-sdk`, the installer installs only this package and tells
you how to add the ProHand SDK. `gloves`, `monitor` and `calibrate` do not
need the ProHand SDK. `teleop` needs it.

The `integrated` mode uses the same install command and the same bridge. It
also needs USB access to the dongle: put the MANUS device rules file
`70-manus-hid.rules` into `/etc/udev/rules.d/`, as the section "Device rules"
of the MANUS Linux guide (https://docs.manus-meta.com/3.2.1/Plugins/SDK/Linux/) tells. Then reboot.

To check the archive yourself, run this in its folder. It must print
`MANUS_Core_3.2.1_SDK_Linux.tar.gz: OK`:

```bash
echo "c2bafd19824ecb458d34e2f559fbd51dd1c7118288c75c24ec5163d6b4135f46  MANUS_Core_3.2.1_SDK_Linux.tar.gz" | sha256sum -c
```

`--manus-sdk` also accepts the folder where you unpacked the archive, or its
`ManusSDK` folder (with `lib/amd64/` or `lib/aarch64/`). The installer uses
only the library of this platform. These are the libraries in the archive and
their SHA-256 values:

| Platform | Library in the archive | SHA-256 |
|---|---|---|
| `linux-x64` (x86_64) | `C++/SDKClient/ManusSDK/lib/amd64/libManusSDK-amd64.so` | `0d8ec3bfeaec7658ea4d5ff41bad4e14260ed01a5c96099dcd8235bcb2b1357f` |
| `linux-arm64` (aarch64) | `C++/SDKClient/ManusSDK/lib/aarch64/libManusSDK-aarch64.so` | `fd1722a0af94e632a51628dbaa1e748a1619b0e6b733326d4a245421cd6ef780` |

To see the status (package, bridge, ProHand SDK) and install nothing:

```bash
./install.sh --check
```

Run `./install.sh --help` for all options.

### 3. Activate the environment

Activate the environment in each new terminal to use `proception-hand-manus`
directly:

```bash
source .venv/bin/activate
```

For another environment, use its `bin/python` and `bin/activate`.

### With `just`

The justfile gives the same steps. All arguments go to the command. The
justfile puts `$PROHAND_MANUS_VENV/bin` (default `.venv/bin`) on `PATH`, so its
commands work without `source .venv/bin/activate`.

```bash
just install --manus-sdk <MANUS_Core_3.2.1_SDK_Linux.tar.gz> --prohand-sdk <prohand-sdk-release>
just check
```

To use another environment with `just`, set `PROHAND_MANUS_VENV` for
`just install` and for all other `just` commands:

```bash
export PROHAND_MANUS_VENV=<venv-folder>
just install --manus-sdk <MANUS_Core_3.2.1_SDK_Linux.tar.gz> --prohand-sdk <prohand-sdk-release>
just gloves --manus-mode remote
```

To build the bridge yourself, see [bridge/README.md](bridge/README.md). To use
a bridge from another folder, set `PROCEPTION_MANUS_BRIDGE` to its path.

## Quick Start

### 1. Start the hand drivers

The first time, install the udev rules of the ProHand SDK release, so that
the driver can open the hand without root. Then unplug and plug in the hand:

```bash
cd <prohand-sdk-release>/driver/udev && ./install-udev-rules.sh
```

Start one driver for each hand, from the `driver/linux-x64/` folder (x86_64)
or the `driver/linux-arm64/` folder (aarch64) of your ProHand SDK release. Use
the serial number of each hand. Run each driver in its own terminal.

```bash
./prohand-headless-ipc-host --serial <LEFT_SERIAL> --node hand-left
./prohand-headless-ipc-host --serial <RIGHT_SERIAL> --node hand-right
```

### 2. Start Manus Core

Start Manus Core on the Windows PC and calibrate the gloves in Manus Core. This
PC must reach the Windows PC on your network. The commands below use
`--manus-mode remote`, which connects to the first Manus Core found (host `0`).
If your network has more than one Manus Core, add `--host-index N`. For the
integrated mode (no Manus Core), use `--manus-mode integrated` instead.

### 3. Check the gloves

Check that the package sees the gloves:

```bash
proception-hand-manus gloves --manus-mode remote
```

### 4. Check the joint targets

No hand moves. Open and close your hands and look at the numbers:

```bash
proception-hand-manus monitor --hands both --manus-mode remote
```

### 5. Make a profile for each person

Optional, recommended. `calibrate` reads the gloves only. No hand moves. See
[Calibrate for each person](docs/USAGE.md#calibrate-for-each-person).

```bash
proception-hand-manus calibrate --hands both --out my_profile.toml --manus-mode remote
```

### 6. Start teleoperation

Put your hands in a relaxed open pose, then press Enter:

```bash
proception-hand-manus teleop --hands both --manus-mode remote
```

With your own profile, add `--profile my_profile.toml`. Press Ctrl-C to stop.
The package turns streaming off before it exits.

For one hand, use `--hands left` or `--hands right`. Then start only the driver
of that hand.

## Commands at a glance

| Command | With `just` | What it does | Main options |
|---|---|---|---|
| `proception-hand-manus gloves` | `just gloves --manus-mode remote` | Lists the gloves that Manus reports, with their side and ID. | `--manus-mode`, `--host-index` |
| `proception-hand-manus monitor` | `just monitor --hands both --manus-mode remote` | Prints the joint targets (degrees) two times each second. No hand moves. | `--hands`, `--profile`, `--left-glove`, `--right-glove` |
| `proception-hand-manus calibrate` | `just calibrate --hands both --manus-mode remote` | Makes a mapping profile for one person from 4 held poses. No hand moves. | `--hands`, `--out`, `--force`, `--base` |
| `proception-hand-manus teleop` | `just teleop --hands both --manus-mode remote` | Drives the hands. | `--hands`, `--profile`, `--torque`, `--left-driver`, `--right-driver`, `--yes` |

On Linux, give each command `--manus-mode remote` (Manus Core on a Windows PC)
or `--manus-mode integrated` (no Manus Core). The default, `local`, needs Manus
Core on this PC, and Manus Core runs on Windows only. All commands also accept
`--host-index N` and `--bridge PATH`. For each option and its default, see
[docs/USAGE.md](docs/USAGE.md#options).

## Safety

- Keep people and objects clear of the hands when a hand can move (`teleop`).
- Start with one hand and a low torque, for example `--torque 0.3`. Check a new
  profile with `monitor` first.
- To stop, press Ctrl-C. If a hand does not stop, turn off the power of the
  hand.

For the safety behaviour of the package (joint limits, speed limit, glove
dropout, driver checks), see [docs/USAGE.md](docs/USAGE.md#safety).

## Examples

`examples/teleop_one_hand.py` drives the right hand from the right glove for
30 s. It uses Manus Core on the Windows PC (`remote` mode, host `0`). Start the
driver of the right hand first.

```bash
just example
```

Or, in the activated environment, run `python examples/teleop_one_hand.py`.
See [examples/README.md](examples/README.md) for how to run it, and
[docs/EXAMPLES.md](docs/EXAMPLES.md) for command recipes and the example
explained step by step.

## Documentation

- [Usage guide](docs/USAGE.md): commands, options, calibration, safety, privacy, troubleshooting
- [Examples](docs/EXAMPLES.md) · [Example programs](examples/README.md)
- [Python API](docs/API.md)
- [Mapping profile](docs/PROFILE.md)
- [Glove bridge](bridge/README.md): build, command line, output protocol
- [Release index](INDEX.md) · [Manifest](MANIFEST.txt) · [Changelog](CHANGELOG.md)

## Branches and versions

Each product line has its own branch. Each release of a line is a tag named
`<line>/<version>`:

```bash
git clone --branch release/gen2 --single-branch https://github.com/Proception-AI/prohand-manus.git
# List the releases of this line
git tag -l 'gen2/*'
# Pin to this release
git checkout gen2/2.0.0.0
```

## Platform Support

| Platform | Supported |
|---|---|
| Linux x86_64 (`linux-x64`), Ubuntu 22.04 or 24.04 | Yes |
| Linux aarch64 (`linux-arm64`, for example Jetson Orin or DGX Spark), Ubuntu 22.04 or 24.04 | Yes |
| macOS | No |
| Windows | No |

The MANUS SDK for Linux has one library for x86_64 and one for aarch64. The
installer uses the library of this PC. Other platforms are not supported.

The glove bridges in this release need glibc 2.28 or later. They
have the C++ runtime linked in. The MANUS library needs glibc
2.29 or later. The bridges are tested on Ubuntu 22.04 and
24.04. The package needs Python 3.10 or later, so Ubuntu 20.04 is not
supported.

## Support

- **Issues**: https://github.com/Proception-AI/prohand-manus/issues
- **Email**: support@proception.ai
- **Contributing**: see [CONTRIBUTING.md](CONTRIBUTING.md)
- **Security**: see [SECURITY.md](SECURITY.md)

## License

See [LICENSE](LICENSE). The examples are MIT, the docs are CC BY 4.0, and the Python package, the glove bridge and the
installer are proprietary. Third-party components have their own licences; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The MANUS SDK is not in this release. Manus Technology Group B.V. licenses it
to you under the MANUS Software License Agreement, which you accept when you get
it from MANUS. You need your own MANUS account and MANUS licence. See
[bridge/NOTICE](bridge/NOTICE).
