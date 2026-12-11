# Examples

Example programs for the `proception_hand_manus` Python API.

| Example | What it does |
|---|---|
| `teleop_one_hand.py` | Drives the right ProHand Gen2 Power hand from the right Manus glove for 30 s. It uses Manus Core on a Windows PC on your network (`remote` mode, host `0`), the packaged profile and the driver node `hand-right`. |

## Prerequisites

1. Install the package and the ProHand SDK (`./install.sh` with `--prohand-sdk`). See
   [Install](../README.md#install).

1. Start the driver of the right hand from the `driver/linux-x64/` folder
   (x86_64) or the `driver/linux-arm64/` folder (aarch64) of your ProHand SDK
   release:

   ```bash
   ./prohand-headless-ipc-host --serial <RIGHT_SERIAL> --node hand-right
   ```

1. Start Manus Core on the Windows PC and calibrate the gloves in Manus Core.

## Run

From the release folder:

```bash
just example
```

Or, in the activated environment:

```bash
source .venv/bin/activate
python examples/teleop_one_hand.py
```

The right hand moves. Keep people and objects clear of the hand. Press Ctrl-C to
stop before the 30 s end.

For the example explained step by step and how to change it (two hands, your
own profile, a driver over TCP, the integrated mode), see
[docs/EXAMPLES.md](../docs/EXAMPLES.md#the-example-program).
