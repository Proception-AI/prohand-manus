# ProHand Gen2 Power Manus teleoperation. Run `just` to list the commands.

set positional-arguments

venv := env_var_or_default("PROHAND_MANUS_VENV", "")
export PATH := join(justfile_directory(), if venv == "" { ".venv" } else { venv }, "bin") + ":" + env_var("PATH")

[private]
default:
    @just --list

# Install the package and the ProHand SDK into .venv (or $PROHAND_MANUS_VENV) and set up the glove bridge, e.g. just install --manus-sdk ARCHIVE --prohand-sdk DIR
install *args:
    ./install.sh "$@"

# Report the package, the glove bridge and the ProHand SDK; install nothing
check:
    ./install.sh --check

# List the gloves that Manus reports
gloves *args:
    proception-hand-manus gloves "$@"

# Print the hand joint targets from the gloves; no hand moves, e.g. just monitor --hands both --manus-mode remote
monitor *args:
    proception-hand-manus monitor "$@"

# Make a mapping profile for one person from four held poses; no hand moves, e.g. just calibrate --hands both --manus-mode remote
calibrate *args:
    proception-hand-manus calibrate "$@"

# Drive the hands from the gloves, e.g. just teleop --hands both --manus-mode remote
teleop *args:
    proception-hand-manus teleop "$@"

# Run examples/teleop_one_hand.py: the right hand from the right glove, from Python
example:
    python examples/teleop_one_hand.py
