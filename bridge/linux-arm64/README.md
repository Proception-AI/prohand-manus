# Glove Bridge Binaries

Version: 2.0.0.0
Release Date: 2026-12-08

This folder is for one platform. The file `PLATFORM` names it: `linux-x64` is for x86_64 PCs, `linux-arm64` is for
aarch64 (ARM64) PCs. `install.sh` finds the platform of this PC with `uname -m`.

## Included Binaries

- **manus-bridge**: the glove bridge for the `remote` mode (Manus Core on a Windows PC) and the `integrated` mode (the
  dongle on this PC, no Manus Core). It needs `lib/libManusSDK.so`.

## Libraries

The MANUS SDK library is not in this release. You download MANUS SDK 3.2.1 from MANUS (see "Install"
in the main README). `install.sh` copies the MANUS library of this platform from it to `lib/libManusSDK.so`. The
bridge finds it there.

`manus-sdk.env` gives the MANUS SDK archive, the path of the library of this platform in the archive, and their
SHA-256 values. `install.sh` checks them.

## Usage

See the main README and `docs/USAGE.md`. To build the bridge yourself, see `bridge/README.md`.
