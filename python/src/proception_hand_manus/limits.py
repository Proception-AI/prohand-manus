"""Joint limits of the ProHand Gen2 Power, in SDK joint order."""

from __future__ import annotations

import math
import numbers
from collections.abc import Sequence
from dataclasses import dataclass

from .joints import JOINT_COUNT, JOINT_NAMES, Side

_RANGE_DEG: dict[str, tuple[float, float]] = {
    "thumb_abd": (0.0, 90.0),
    "thumb_mcp": (-20.0, 40.0),
    "thumb_pip": (-30.0, 70.0),
    "thumb_dip": (-45.0, 20.0),
    "index_abd": (-25.0, 25.0),
    "index_mcp": (-15.0, 90.0),
    "index_pip": (-45.0, 90.0),
    "index_dip": (0.0, 90.0),
    "middle_abd": (-15.0, 15.0),
    "middle_mcp": (-15.0, 90.0),
    "middle_pip": (-45.0, 90.0),
    "middle_dip": (0.0, 90.0),
    "ring_abd": (-15.0, 15.0),
    "ring_mcp": (-15.0, 90.0),
    "ring_pip": (-45.0, 90.0),
    "ring_dip": (0.0, 90.0),
    "pinky_abd": (-25.0, 25.0),
    "pinky_mcp": (-15.0, 90.0),
    "pinky_pip": (-45.0, 90.0),
    "pinky_dip": (0.0, 90.0),
}


def _angles(values: Sequence[float], name: str) -> tuple[float, ...]:
    try:
        items = tuple(values)
    except TypeError:
        raise ValueError(f"{name} must be a sequence of {JOINT_COUNT} numbers, got {values!r}") from None
    if len(items) != JOINT_COUNT:
        raise ValueError(f"{name} must have {JOINT_COUNT} values, got {len(items)}")
    for index, value in enumerate(items):
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ValueError(f"{name}[{index}] ({JOINT_NAMES[index]}) must be a number, got {value!r}")
        if not math.isfinite(value):
            raise ValueError(f"{name}[{index}] ({JOINT_NAMES[index]}) must be finite, got {value!r}")
    return tuple(float(value) for value in items)


@dataclass(frozen=True)
class JointLimits:
    """Lower and upper limit of each of the 20 joints, in radians, SDK joint order."""

    lower_rad: tuple[float, ...]
    """Lowest allowed angle per joint, in radians."""
    upper_rad: tuple[float, ...]
    """Highest allowed angle per joint, in radians."""

    def __post_init__(self) -> None:
        object.__setattr__(self, "lower_rad", _angles(self.lower_rad, "lower_rad"))
        object.__setattr__(self, "upper_rad", _angles(self.upper_rad, "upper_rad"))
        for name, lower, upper in zip(JOINT_NAMES, self.lower_rad, self.upper_rad, strict=True):
            if not lower < upper:
                raise ValueError(f"{name}: lower limit {lower} rad must be below upper limit {upper} rad")

    def clamp(self, angles_rad: Sequence[float]) -> tuple[float, ...]:
        """Return ``angles_rad`` with each joint held inside its limits.

        Raises ``ValueError`` unless the input is exactly 20 finite numbers.
        """
        angles = _angles(angles_rad, "angles_rad")
        return tuple(
            min(max(angle, lower), upper)
            for angle, lower, upper in zip(angles, self.lower_rad, self.upper_rad, strict=True)
        )


_HAND_LIMITS = JointLimits(
    lower_rad=tuple(math.radians(_RANGE_DEG[name][0]) for name in JOINT_NAMES),
    upper_rad=tuple(math.radians(_RANGE_DEG[name][1]) for name in JOINT_NAMES),
)
_LIMITS = {Side.LEFT: _HAND_LIMITS, Side.RIGHT: _HAND_LIMITS}


def limits_for(side: Side) -> JointLimits:
    """Return the joint limits of the ProHand Gen2 Power for ``side``. Left and right hands have the same limits."""
    return _LIMITS[Side(side)]
