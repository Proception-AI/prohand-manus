"""Fit a glove-to-hand mapping profile for one person from four held poses.

The fit keeps the :func:`retarget` mapping: ``joint_rad = radians(glove_deg + offset_deg) * calibration * direction``.
Each fitted joint reads 0 at the Open pose. A two-point joint also reads its full target at its full pose:

- index, middle, ring and pinky mcp, pip and dip: the upper joint limit at the Fist pose;
- index, ring and pinky abd: at the Spread pose, the joint limit on the side to which the base profile moves it.

Middle abd and the four thumb joints get only an offset; their gain and direction stay those of the base profile.
A joint whose glove angle moves less than :data:`MIN_RANGE_DEG` keeps all its base values.
"""

from __future__ import annotations

import math
import numbers
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum

from .joints import FINGERS, JOINT_COUNT, JOINT_NAMES, Side
from .limits import JointLimits, limits_for
from .retarget import Profile, SideProfile, retarget

MIN_RANGE_DEG = 15.0
"""A joint whose glove angle moves less than this between its rest and full pose keeps the base values."""
STILL_LIMIT_DEG = 5.0
"""A pose is still when no glove angle moves more than this while it is recorded."""
THUMB_CHECK_DEG = 20.0
"""At the Thumb pose, a thumb abd more than this below its upper limit gives a warning."""

_MANUS_ANGLES = ("spread", "MCP stretch", "PIP stretch", "DIP stretch")
GLOVE_ANGLE_NAMES: tuple[str, ...] = tuple(f"{finger} {angle}" for finger in FINGERS for angle in _MANUS_ANGLES)
"""Names of the 20 Manus ergonomics angles of one glove, in bridge order."""

_THUMB_GLOVE_INDEX = (0, 1, 1, 3)
_PINKY = len(FINGERS) - 1


class CalibrationPose(str, Enum):
    """The poses of a calibration, in the order a person holds them."""

    OPEN = "open"
    FIST = "fist"
    SPREAD = "spread"
    THUMB = "thumb"

    @property
    def label(self) -> str:
        """The pose name for people, e.g. ``Open``."""
        return self.value.capitalize()

    @property
    def instruction(self) -> str:
        """What the person does for this pose."""
        return _INSTRUCTIONS[self]


_INSTRUCTIONS = {
    CalibrationPose.OPEN: "Hand flat, fingers together, thumb next to the index finger.",
    CalibrationPose.FIST: "Fingers fully closed, thumb over the middle finger.",
    CalibrationPose.SPREAD: "Hand flat, fingers spread as wide as possible.",
    CalibrationPose.THUMB: "Thumb tip on the base of the little finger, other fingers flat.",
}


class FitMethod(str, Enum):
    """How the values of one joint were found."""

    TWO_POINT = "fit"
    """Offset, gain and direction from the Open pose and the full pose of the joint."""
    OFFSET = "offset"
    """Offset from the Open pose; gain and direction from the base profile."""
    BASE = "base"
    """All values from the base profile, because the glove angle moved too little."""


def _glove_angles(values: Sequence[float], name: str) -> tuple[float, ...]:
    try:
        items = tuple(values)
    except TypeError:
        raise ValueError(f"{name} must be a sequence of {JOINT_COUNT} glove angles, got {values!r}") from None
    if len(items) != JOINT_COUNT:
        raise ValueError(f"{name} must have {JOINT_COUNT} glove angles, got {len(items)}")
    for index, value in enumerate(items):
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
            raise ValueError(f"{name}[{index}] ({GLOVE_ANGLE_NAMES[index]}) must be a finite number, got {value!r}")
    return tuple(float(value) for value in items)


@dataclass(frozen=True)
class PoseReading:
    """One glove during one held pose: the median of each glove angle and how much the glove moved."""

    median_deg: tuple[float, ...]
    """Median of each of the 20 glove angles, in degrees."""
    spread_deg: float
    """The largest range (max - min) of one glove angle over the frames, in degrees."""
    widest_angle: str
    """The name of the glove angle with that range."""
    frame_count: int

    @property
    def still(self) -> bool:
        """True when no glove angle moved more than :data:`STILL_LIMIT_DEG`."""
        return self.spread_deg <= STILL_LIMIT_DEG

    @classmethod
    def from_frames(cls, frames: Sequence[Sequence[float]]) -> PoseReading:
        """Summarize the 20 glove angles of each frame. Raises ``ValueError`` on no frames or a bad frame."""
        if not frames:
            raise ValueError("a pose needs at least one glove frame")
        columns = list(zip(*(_glove_angles(frame, f"frame {i}") for i, frame in enumerate(frames)), strict=True))
        ranges = [max(column) - min(column) for column in columns]
        widest = max(range(JOINT_COUNT), key=ranges.__getitem__)
        return cls(
            median_deg=tuple(statistics.median(column) for column in columns),
            spread_deg=ranges[widest],
            widest_angle=GLOVE_ANGLE_NAMES[widest],
            frame_count=len(frames),
        )


@dataclass(frozen=True)
class JointFit:
    """The fitted values of one joint of one side."""

    side: Side
    joint: str
    """Joint name, see ``JOINT_NAMES``."""
    method: FitMethod
    offset_deg: float
    calibration: float
    direction: int


@dataclass(frozen=True)
class CalibrationResult:
    """The fitted profile, the values of each fitted joint, and warnings for the person to read."""

    profile: Profile
    """Both sides. A side with no poses is a copy of the base profile."""
    joints: tuple[JointFit, ...]
    """The 20 joints of each calibrated side, in side then SDK joint order."""
    warnings: tuple[str, ...]


def fit_profile(
    poses: Mapping[Side, Mapping[CalibrationPose, Sequence[float]]],
    base: Profile,
) -> CalibrationResult:
    """Fit a profile from the median glove angles (degrees) of each pose, for one or both sides.

    ``poses[side][pose]`` holds the 20 glove angles of that side at that pose, in bridge order.
    Each given side needs all four poses. The DIP gates and ``thumb_dip_gain`` stay those of ``base``.
    Raises ``ValueError`` on a missing pose or a bad glove angle.
    """
    if not poses:
        raise ValueError("poses must hold at least one side")
    unknown = [key for key in poses if key not in tuple(Side)]
    if unknown:
        raise ValueError(f"poses has an unknown side {unknown[0]!r} (use left or right)")
    sides = {side: base.for_side(side) for side in Side}
    joints: list[JointFit] = []
    warnings: list[str] = []
    for side in Side:
        if side not in poses:
            continue
        side_poses = _checked_poses(side, poses[side])
        sides[side], side_joints, side_warnings = _fit_side(side, side_poses, base.for_side(side))
        joints += side_joints
        warnings += side_warnings
    return CalibrationResult(Profile(sides[Side.LEFT], sides[Side.RIGHT]), tuple(joints), tuple(warnings))


def _checked_poses(
    side: Side, poses: Mapping[CalibrationPose, Sequence[float]]
) -> dict[CalibrationPose, tuple[float, ...]]:
    missing = [pose.value for pose in CalibrationPose if pose not in poses]
    if missing:
        raise ValueError(f"the {side.value} side has no {', '.join(missing)} pose")
    return {pose: _glove_angles(poses[pose], f"{side.value} {pose.value}") for pose in CalibrationPose}


def _glove_index(finger: int, joint: int) -> int:
    return _THUMB_GLOVE_INDEX[joint] if finger == 0 else 4 * finger + joint


def _full_pose(finger: int, joint: int) -> CalibrationPose | None:
    if finger == 0 or (finger == 2 and joint == 0):
        return None
    return CalibrationPose.SPREAD if joint == 0 else CalibrationPose.FIST


def _full_target_rad(index: int, moved_deg: float, base: SideProfile, limits: JointLimits) -> float:
    finger, joint = divmod(index, 4)
    if joint != 0:
        return limits.upper_rad[index]
    base_move = moved_deg * base.calibration[finger][joint] * base.direction[finger][joint]
    return limits.upper_rad[index] if base_move > 0.0 else limits.lower_rad[index]


def _fit_side(
    side: Side, poses: dict[CalibrationPose, tuple[float, ...]], base: SideProfile
) -> tuple[SideProfile, list[JointFit], list[str]]:
    limits = limits_for(side)
    offset = [list(row) for row in base.offset_deg]
    calibration = [list(row) for row in base.calibration]
    direction = [list(row) for row in base.direction]
    fits: list[JointFit] = []
    warnings: list[str] = []
    for index, name in enumerate(JOINT_NAMES):
        finger, joint = divmod(index, 4)
        glove = _glove_index(finger, joint)
        rest_deg = poses[CalibrationPose.OPEN][glove]
        method = FitMethod.OFFSET
        full_pose = _full_pose(finger, joint)
        if full_pose is not None:
            moved_deg = poses[full_pose][glove] - rest_deg
            if abs(moved_deg) < MIN_RANGE_DEG:
                method = FitMethod.BASE
                warnings.append(
                    f"{side.value} {name}: the glove angle moved only {abs(moved_deg):.1f} deg from the Open to the "
                    f"{full_pose.label} pose (less than {MIN_RANGE_DEG:g} deg). This joint keeps the base values."
                )
            else:
                method = FitMethod.TWO_POINT
                gain = _full_target_rad(index, moved_deg, base, limits) / math.radians(moved_deg)
                calibration[finger][joint] = round(abs(gain), 4)
                direction[finger][joint] = 1.0 if gain > 0.0 else -1.0
        if method is not FitMethod.BASE:
            offset[finger][joint] = round(-rest_deg, 2) + 0.0
        fits.append(
            JointFit(
                side,
                name,
                method,
                offset[finger][joint],
                calibration[finger][joint],
                int(direction[finger][joint]),
            )
        )
    fitted = replace(
        base,
        offset_deg=tuple(map(tuple, offset)),
        calibration=tuple(map(tuple, calibration)),
        direction=tuple(map(tuple, direction)),
    )
    warnings += _dip_gate_warnings(side, poses[CalibrationPose.FIST], fitted)
    warnings += _thumb_warnings(side, poses[CalibrationPose.THUMB], fitted, limits)
    return fitted, fits, warnings


def _dip_gate_warnings(side: Side, fist_deg: tuple[float, ...], profile: SideProfile) -> list[str]:
    warnings = []
    for finger in range(1, len(FINGERS)):
        key = "pinky_dip_gate_deg" if finger == _PINKY else "finger_dip_gate_deg"
        gate_deg = getattr(profile, key)
        pip_deg = fist_deg[4 * finger + 2] + profile.offset_deg[finger][2]
        if pip_deg < gate_deg:
            warnings.append(
                f"{side.value} {FINGERS[finger]}_dip: at the Fist pose the PIP angle with offset is {pip_deg:.0f} deg, "
                f"below {key} = {gate_deg:g}. This DIP joint does not move. Lower {key} in the profile to use it."
            )
    return warnings


def _thumb_warnings(side: Side, thumb_deg: tuple[float, ...], profile: SideProfile, limits: JointLimits) -> list[str]:
    abd_rad = limits.clamp(retarget(thumb_deg, profile))[0]
    upper_rad = limits.upper_rad[0]
    if upper_rad - abd_rad <= math.radians(THUMB_CHECK_DEG):
        return []
    return [
        f"{side.value} thumb_abd: at the Thumb pose it reads {math.degrees(abd_rad):.0f} deg; the hand reaches "
        f"{math.degrees(upper_rad):.0f} deg. The thumb gains are not fitted: tune the thumb calibration by hand."
    ]
