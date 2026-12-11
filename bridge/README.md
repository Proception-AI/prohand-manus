# manus-bridge

Powered by Manus.

`manus-bridge` reads Manus glove ergonomics data with the Manus SDK and writes it to stdout as JSON lines.
The Python package reads these lines. It does the mapping, the limits and the hand control.

One binary serves all modes. It uses the MANUS SDK library `libManusSDK.so`. `--mode` selects the mode when the
bridge starts:

| Mode | Manus Core |
| --- | --- |
| `local` | Manus Core on this PC. Manus Core runs on Windows only, so this mode does not work on Linux. |
| `remote` | Manus Core on a Windows PC on the network. |
| `integrated` | No Manus Core. The SDK talks to the dongle on this PC. |

## Requirements

- Linux on x86_64 or aarch64 (ARM64), CMake 3.16 or newer, a C++17 compiler.
- The `ManusSDK` folder of the MANUS SDK for Linux, of the version in [INDEX.md](../INDEX.md), with `include/` and
  `lib/amd64/` (x86_64) or `lib/aarch64/` (aarch64). You download the MANUS SDK from MANUS: see "Install" in the main
  README.
- The system libraries that the MANUS library needs: `libusb-1.0-0`, `libudev1`, `libzmq5`, `zlib1g`, `libgomp1` and
  `libcurl4` (`libcurl4t64` on Ubuntu 24.04).
- For integrated mode: a MANUS licence with the SDK (integrated) feature, and USB access to the dongle (the udev rule
  in the MANUS Linux guide).

The bridges in `linux-x64/bin/` (x86_64) and `linux-arm64/bin/` (aarch64) of the release are built for the glibc
version in [INDEX.md](../INDEX.md) or later, with the C++ runtime linked in. They need the MANUS library by the name
`libManusSDK.so` in `../lib`. `install.sh` puts it there.
A bridge that you build with CMake runs only on the OS version where you build it, or a newer one.

## Build

```sh
cmake -S bridge -B bridge/build -DMANUS_SDK_DIR=/path/to/ManusSDK
cmake --build bridge/build -j4
cmake --install bridge/build --prefix /path/to/install
```

- `MANUS_SDK_DIR` is the `ManusSDK` folder with `include/ManusSDK.h` and `lib/amd64/` or `lib/aarch64/`. You can also
  give it in the environment variable `MANUS_SDK_DIR`.
- CMake uses the MANUS library for the processor of the build PC: `lib/amd64/libManusSDK-amd64.so` on x86_64,
  `lib/aarch64/libManusSDK-aarch64.so` on aarch64. Other processors are an error.
- The build directory has `bin/manus-bridge` and `lib/libManusSDK.so`, a link to the MANUS library.
- The install step puts `manus-bridge` in `bin/`. It copies the MANUS library to `lib/libManusSDK.so`.
- It also copies `NOTICE`, `LICENSE` and `THIRD_PARTY_NOTICES.md` into `share/doc/manus-bridge/`.
  Keep them with the binary and the library.
- The bridge finds the MANUS library only in `../lib` next to `bin/`, in the build directory and in the install
  directory.

## Command line

```text
manus-bridge [--mode integrated|local|remote] [--host-index N] [--list] [--help]
```

| Option | Default | Description |
| --- | --- | --- |
| `--mode local` | yes | Connect to Manus Core on this PC. Manus Core runs on Windows only, so on Linux use `remote` or `integrated`. |
| `--mode remote` | | Find Manus Core on the local network and connect to host `N`. |
| `--mode integrated` | | No Manus Core. The SDK talks to the dongle. |
| `--host-index N` | `0` | The host to use from the found hosts. Not used in integrated mode. |
| `--list` | | Connect, print the gloves, then exit. |
| `-h`, `--help` | | Print the help to stdout, then exit 0. |

The bridge tries to connect for 10 s. If it cannot connect, it writes the cause to stderr and exits with code 1.
If the connection is lost later, it writes `{"event":"disconnected"}` and exits with code 3.
SIGINT and SIGTERM stop the SDK and exit with code 0.
A bad argument exits with code 2.

## Stdout protocol

Each line on stdout is one JSON object. The bridge flushes each line.
All logs and errors go to stderr, also the logs of the Manus SDK.

Stream mode (no `--list`):

```json
{"event":"connected"}
{"side":"left","glove_id":123,"ergonomics_deg":[20 numbers]}
{"side":"right","glove_id":456,"ergonomics_deg":[20 numbers]}
{"event":"disconnected"}
```

- `{"event":"connected"}` comes when the SDK connects. `{"event":"disconnected"}` comes when the connection is lost;
  the bridge then exits with code 3, so the program that reads it stops.
- The bridge writes one ergonomics line for each glove in each ergonomics update from the SDK. It writes only gloves with a known side.
- `ergonomics_deg` has 20 values in degrees, in Manus `ErgonomicsDataType` order for that side:
  thumb, index, middle, ring, pinky. The thumb has CMC spread, CMC stretch, MCP stretch, IP stretch.
  Each other finger has MCP spread, MCP stretch, PIP stretch, DIP stretch.
- If a frame has a value that is not finite, the bridge does not write it.

List mode (`--list`): the bridge waits until Manus reports a left and a right glove, or for 10 s. Then it writes
one line per glove and exits 0.

```json
{"event":"glove","glove_id":123,"side":"left"}
```

In list mode the bridge writes no other lines. A glove with no known side is reported on stderr only.

## Licence

This software does not contain the Manus SDK or any source code from Manus. It uses the Manus SDK through
its API. You get the Manus SDK from Manus, under the Manus Software License Agreement. See `NOTICE` and
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
