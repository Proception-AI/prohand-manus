# ProHand Gen2 Power Manus Teleoperation Release Index

**Current Release**: 2.0.0.0
**Release Date**: 2026-12-08

## Version Information

- **Package Version**: 2.0.0.0
- **Product Line**: gen2 (branch `release/gen2`, tag `gen2/2.0.0.0`)
- **ProHand SDK**: 2.0.6.0 or later
- **MANUS SDK for Linux**: 3.2.1, not included. Download `MANUS_Core_3.2.1_SDK_Linux.tar.gz` from MANUS (SHA-256 `c2bafd19824ecb458d34e2f559fbd51dd1c7118288c75c24ec5163d6b4135f46`); see "Install" in README.md
- **Platforms**: `linux-x64` (x86_64) and `linux-arm64` (aarch64), Ubuntu 22.04 or 24.04
- **glibc**: 2.28 or later (the glove bridge in `bridge/<platform>/bin/`), 2.29 or later (the MANUS library)

## Release Contents

The release is unpacked, not a tarball. You can read every file on GitHub and use the repository directly.

### Python package (`python/`)

- `python/proception_hand_manus-*-py3-none-any.whl` - the built package (wheel). `install.sh` installs it
- `python/pyproject.toml` - package `proception-hand-manus`
- `python/src/proception_hand_manus/` - source: commands, glove input, mapping, joint limits, hand link, teleop loop

### Glove bridge (`bridge/`)

- `bridge/src/`, `bridge/CMakeLists.txt` - C++ source of the glove bridge
- `bridge/linux-x64/bin/manus-bridge` - the glove bridge for x86_64, for the `local`, `remote` and `integrated`
  modes
- `bridge/linux-arm64/bin/manus-bridge` - the same glove bridge for aarch64 (ARM64)
- `bridge/<platform>/lib/` - for the MANUS library. `install.sh` puts it here
- `bridge/<platform>/manus-sdk.env` - the MANUS SDK archive, the library of this platform in it, and their SHA-256
  values. `install.sh` checks them

The MANUS SDK library is not in this release. `install.sh` finds the platform of this PC with `uname -m`. It copies
the MANUS library of that platform from the MANUS SDK archive that you download from MANUS to
`bridge/<platform>/lib/libManusSDK.so`.

### Documentation

- `README.md` - overview and quick start
- `docs/` - usage, Python API, mapping profiles, examples
- `examples/` - example programs

## Installation

```bash
git clone --branch release/gen2 --single-branch https://github.com/Proception-AI/prohand-manus.git
cd prohand-manus
./install.sh --manus-sdk <MANUS_Core_3.2.1_SDK_Linux.tar.gz> --prohand-sdk <prohand-sdk-release>
source .venv/bin/activate
```

Download `MANUS_Core_3.2.1_SDK_Linux.tar.gz` from MANUS first. You do not unpack it. The installer checks its SHA-256 and installs
the missing system packages. `--prohand-sdk` is optional: it installs the ProHand SDK from its release folder (only
`teleop` needs it). See "Install" in `README.md`.

## Version History

This release is on the `gen2` product line (branch `release/gen2`). Each release of a line is a tag named
`<line>/<version>`:

```bash
git tag -l 'gen2/*'
```

To check out this release:

```bash
git checkout gen2/2.0.0.0
```

## Manifest

See [MANIFEST.txt](MANIFEST.txt) for the checksums of all files.

## Support

- Documentation: `README.md` and `docs/`
- Issues: https://github.com/Proception-AI/prohand-manus/issues
- Email: support@proception.ai
