"""Drive the right ProHand Gen2 Power hand from the right Manus glove for 30 seconds.

Start the driver first, from driver/linux-x64/ of your ProHand SDK release:
./prohand-headless-ipc-host --serial <RIGHT_SERIAL> --node hand-right
"""

import threading

from proception_hand_manus import (
    GloveSource,
    HandLink,
    ManusMode,
    Side,
    TeleopSession,
    bridge_command,
    find_bridge,
)

bridge = find_bridge(ManusMode.REMOTE)
stop = threading.Event()
timer = threading.Timer(30.0, stop.set)
timer.daemon = True
timer.start()

command = bridge_command(bridge, ManusMode.REMOTE, host_index=0)
with GloveSource(command, sides=(Side.RIGHT,)) as gloves, HandLink(Side.RIGHT) as hand:
    session = TeleopSession(gloves, {Side.RIGHT: hand})
    session.run(stop)
