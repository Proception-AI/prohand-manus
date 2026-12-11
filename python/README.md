# proception-hand-manus

Python package for ProHand Gen2 Power teleoperation with Manus gloves. Powered by Manus.

This folder has the built wheel (`proception_hand_manus-*-py3-none-any.whl`) and its source (`pyproject.toml`,
`src/`). Install it with `install.sh` in the release folder. It makes a virtual environment, installs this package,
sets up the glove bridge and, with `--prohand-sdk`, installs the ProHand SDK. It installs the wheel. If there is no
wheel, it installs from the source.

To install only this package into your own environment, install the wheel from the release folder:

```bash
pip install ./python/proception_hand_manus-*-py3-none-any.whl
```

The wheel needs no build tool. On Python 3.10, pip gets `tomli` from the package index. On Python 3.11 or later, the
wheel install needs no internet access. To install from the source (`pip install ./python`), pip gets the build tool
`hatchling` from the package index.

The package needs the ProHand SDK (`prohand_sdk`) for the `teleop` command. `install.sh --prohand-sdk` installs it.
To install it into your own environment, install it from your ProHand SDK release:

```bash
pip install -e <prohand-sdk-release>/sdk/prohand_sdk/python
```

See the release `README.md`, `docs/USAGE.md` and `docs/API.md`.
