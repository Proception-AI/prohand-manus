# Third-party notices

proception-hand-manus uses the components below. Each component is under its own licence; this file does not
change those licences. The Manus licence is not in this package: you get it from Manus.

| Component | Version | Licence | Used by | In this package |
|---|---|---|---|---|
| Manus SDK (Manus Core SDK) | 3.2.1 for Linux (x86-64 and ARM64) | Manus Software License Agreement | `manus-bridge` | No. You download it from Manus (see "Install" in README.md). `install.sh`, or `cmake --install` when you build the bridge, copies the library for your machine (`libManusSDK-amd64.so` or `libManusSDK-aarch64.so`) from your copy next to the bridge as `libManusSDK.so`. |
| tomli | 2.0 or later | MIT | `proception-hand-manus` on Python 3.10 only | No. pip installs it from PyPI. |
| Proception Hand SDK (`prohand_sdk`) | your SDK release | Proception licence | `proception-hand-manus teleop` | No. It comes with your SDK release. `install.sh --prohand-sdk` installs it from there. |

## Manus SDK

Powered by Manus.

The Manus SDK and Manus Core are the property of Manus Technology Group B.V. They are licensed to you by Manus
under the Manus Software License Agreement, which you accept when you get them from Manus. You need your own Manus
licence for the gloves, Manus Core and the Manus SDK. Integrated mode needs a Manus licence with the SDK and
Integrated features.

This package does not contain the Manus SDK or any source code from Manus. The glove bridge
(`bridge/src/main.cpp`) is Proception code. It uses the Manus SDK through its API: it includes the Manus header
`ManusSDK.h` and calls the Manus SDK functions in `libManusSDK.so`. You get the Manus SDK from Manus; see "Install"
in README.md.

The attribution "Powered by Manus" must not be removed, obscured or changed on any user interface to the Manus
software. This package shows it in this file, in the README, in `proception-hand-manus --help`, when each command
starts, and in `manus-bridge --help`.

The Manus Software License Agreement governs your use of the Manus SDK. It also has privacy terms: Manus can
collect data about the use of its software under the Manus privacy policy (section 5 of the agreement).

## System libraries

The bridge and the Manus SDK also use libraries of the OS: libudev, libusb-1.0, zlib, libzmq, libcurl, libgomp and
the C and C++ runtime libraries. This package does not include them, and the bridge install step does not copy them.
They stay under their own licences, as installed by your OS.

## Python packages

- **tomli** (MIT licence): a dependency on Python 3.10 only. pip installs it from PyPI with its licence.
- **Proception Hand SDK** (`prohand_sdk`, Proception licence): you install it from your SDK release
  (`install.sh --prohand-sdk`). See the `LICENSE` file in that release.
- The development tools in the `dev` extra (pytest, hypothesis, ruff, pyright, pyzmq, pycapnp) are not shipped.
