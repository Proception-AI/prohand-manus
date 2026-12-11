# Changelog

All notable changes to the ProHand Gen2 Power Manus teleoperation will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0.0] — 2026-12-08

### Added

- Drive one or two ProHand Gen2 Power hands with Manus gloves: the proception-hand-manus commands teleop, monitor and gloves
- manus-bridge, one glove bridge for the remote mode (Manus Core) and the integrated mode (dongle only, no Manus Core), built against MANUS SDK 3.2.1. Linux x86_64 (bridge/linux-x64) and aarch64 (bridge/linux-arm64). It needs glibc 2.28 or later. Supported on Ubuntu 22.04 and 24.04
- Safety on each hand: the joint limits of the ProHand Gen2 Power, a speed limit of 4 rad/s and a hold when a glove stops
- proception-hand-manus calibrate: makes a mapping profile for one person from four held poses (Open, Fist, Spread, Thumb). It reads the gloves only; no hand moves
- Python API (TeleopSession, GloveSource, retarget, HandLink, fit_profile, Profile.to_toml) and mapping profiles in TOML
- install.sh: installs the missing system packages, checks the SHA-256 of the MANUS SDK archive (tar.gz), copies the MANUS library for this PC (x86_64 or aarch64, found with uname -m), installs the package wheel into a virtual environment (PROHAND_MANUS_VENV or --venv) and links the glove bridge; --prohand-sdk installs the ProHand SDK from its release folder; --check reports the status
- justfile with the commands install, check, gloves, monitor, calibrate, teleop and example. It uses the virtual environment in PROHAND_MANUS_VENV, else .venv
- Release files like the ProHand SDK release: INDEX.md, MANIFEST.txt with checksums, CONTRIBUTING.md, SECURITY.md, docs/ and examples/
- THIRD_PARTY_NOTICES.md: the third-party components and their licences. Powered by Manus

> **Notes:**
> - The MANUS SDK is not in this package. Download MANUS SDK 3.2.1 (MANUS_Core_3.2.1_SDK_Linux.tar.gz) from MANUS. You do not unpack it: install.sh checks its SHA-256 and copies the MANUS library for this PC to bridge/linux-x64/lib or bridge/linux-arm64/lib.
> - Manus Core runs on Windows only. On Linux, give each command --manus-mode remote (Manus Core on a Windows PC) or --manus-mode integrated (the MANUS dongle on this PC, a MANUS licence with the SDK (integrated) feature, and the MANUS udev rule).
> - This package has no gRPC library. MANUS SDK 3.2.1 does not need one.

---

