"""Hand sides and the 20-joint finger order shared by every module."""

from __future__ import annotations

from enum import Enum

FINGERS: tuple[str, ...] = ("thumb", "index", "middle", "ring", "pinky")
FINGER_JOINTS: tuple[str, ...] = ("abd", "mcp", "pip", "dip")
JOINT_COUNT = len(FINGERS) * len(FINGER_JOINTS)
JOINT_NAMES: tuple[str, ...] = tuple(f"{finger}_{joint}" for finger in FINGERS for joint in FINGER_JOINTS)
"""Joint names in Proception Hand SDK order: thumb[0-3], index[4-7], middle[8-11], ring[12-15], pinky[16-19]."""


class Side(str, Enum):
    """Which hand. One glove drives the hand of the same side."""

    LEFT = "left"
    RIGHT = "right"


def parse_sides(text: str) -> tuple[Side, ...]:
    """Parse ``left``, ``right`` or ``both`` into the sides to run."""
    if text == "both":
        return (Side.LEFT, Side.RIGHT)
    try:
        return (Side(text),)
    except ValueError:
        raise ValueError(f"hands must be 'left', 'right' or 'both', not {text!r}") from None
