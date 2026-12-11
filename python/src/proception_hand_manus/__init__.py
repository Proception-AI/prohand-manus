"""Teleoperate ProHand Gen2 Power hands with Manus gloves.

The pipeline is ``GloveSource`` → ``retarget`` → ``JointLimits.clamp`` → ``HandLink``,
run by ``TeleopSession``. ``fit_profile`` makes a mapping profile for one person from four held poses.
See the README for setup and the ``examples`` folder for code.
"""

from importlib.metadata import version

from .calibration import CalibrationPose, CalibrationResult, FitMethod, JointFit, PoseReading, fit_profile
from .glove import GloveError, GloveFrame, GloveSource, ManusMode, bridge_command, find_bridge, list_gloves
from .hand import HandEndpoints, HandError, HandLink, HandSettings, default_node
from .joints import JOINT_COUNT, JOINT_NAMES, Side, parse_sides
from .limits import JointLimits, limits_for
from .retarget import Profile, SideProfile, retarget
from .session import SessionSettings, SideState, SideTick, TeleopSession

__version__ = version("proception-hand-manus")

__all__ = [
    "JOINT_COUNT",
    "JOINT_NAMES",
    "CalibrationPose",
    "CalibrationResult",
    "FitMethod",
    "GloveError",
    "GloveFrame",
    "GloveSource",
    "HandEndpoints",
    "HandError",
    "HandLink",
    "HandSettings",
    "JointFit",
    "JointLimits",
    "ManusMode",
    "PoseReading",
    "Profile",
    "SessionSettings",
    "Side",
    "SideProfile",
    "SideState",
    "SideTick",
    "TeleopSession",
    "__version__",
    "bridge_command",
    "default_node",
    "find_bridge",
    "fit_profile",
    "limits_for",
    "list_gloves",
    "parse_sides",
    "retarget",
]
