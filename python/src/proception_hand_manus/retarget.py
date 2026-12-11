"""Map Manus glove ergonomics angles to ProHand Gen2 Power joint angles."""

from __future__ import annotations

import math
import numbers
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from importlib import resources
from pathlib import Path
from typing import Any, TypeGuard

from .joints import FINGER_JOINTS, FINGERS, JOINT_COUNT, Side

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

Matrix = tuple[tuple[float, ...], ...]
"""Five rows (thumb, index, middle, ring, pinky) of four columns (abd, mcp, pip, dip)."""

_MATRIX_FIELDS = ("offset_deg", "calibration", "direction")
_GATE_FIELDS = ("finger_dip_gate_deg", "pinky_dip_gate_deg")


class ProfileError(ValueError):
    """A mapping profile is malformed. The message names the key at fault."""


def _is_number(value: object) -> TypeGuard[numbers.Real]:
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _finite(value: object, key: str) -> float:
    if not _is_number(value):
        raise ProfileError(f"{key} must be a number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ProfileError(f"{key} must be finite, got {value!r}")
    return number


def _rows(value: object, count: int, key: str) -> Sequence[object]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ProfileError(f"{key} must be a list of {count} items, got {value!r}")
    if len(value) != count:
        raise ProfileError(f"{key} must have {count} items, got {len(value)}")
    return value


def _matrix(value: object, key: str) -> Matrix:
    matrix = []
    for f, row in enumerate(_rows(value, len(FINGERS), key)):
        cells = _rows(row, len(FINGER_JOINTS), f"{key}[{f}] ({FINGERS[f]})")
        matrix.append(
            tuple(_finite(cell, f"{key}[{f}][{j}] ({FINGERS[f]} {FINGER_JOINTS[j]})") for j, cell in enumerate(cells))
        )
    return tuple(matrix)


@dataclass(frozen=True)
class SideProfile:
    """Glove-to-hand mapping for one side.

    For every joint, the glove angle plus ``offset_deg`` is converted to radians, then multiplied by
    ``calibration`` and ``direction``. Negative results are set to zero, except the abduction of the
    index, middle, ring and pinky fingers.
    """

    offset_deg: Matrix
    """Added to each glove angle, in degrees."""
    calibration: Matrix
    """Unitless gain per joint."""
    direction: Matrix
    """Sign per joint: +1 or -1."""
    thumb_dip_gain: float
    """Unitless gain on the thumb DIP glove angle (after its offset), applied before ``calibration``."""
    finger_dip_gate_deg: float
    """Index, middle and ring DIP stay at zero until their PIP angle (with offset) reaches this, in degrees."""
    pinky_dip_gate_deg: float
    """Pinky DIP stays at zero until its PIP angle (with offset) reaches this, in degrees."""

    def __post_init__(self) -> None:
        for name in _MATRIX_FIELDS:
            object.__setattr__(self, name, _matrix(getattr(self, name), name))
        for f, row in enumerate(self.direction):
            for j, sign in enumerate(row):
                if sign not in (1.0, -1.0):
                    raise ProfileError(
                        f"direction[{f}][{j}] ({FINGERS[f]} {FINGER_JOINTS[j]}) must be +1 or -1, got {sign:g}"
                    )
        object.__setattr__(self, "thumb_dip_gain", _finite(self.thumb_dip_gain, "thumb_dip_gain"))
        for name in _GATE_FIELDS:
            gate_deg = _finite(getattr(self, name), name)
            if gate_deg <= 0.0:
                raise ProfileError(f"{name} must be above 0, got {gate_deg:g}")
            object.__setattr__(self, name, gate_deg)


_SIDE_KEYS = tuple(field.name for field in fields(SideProfile))


@dataclass(frozen=True)
class Profile:
    """Glove-to-hand mappings for both sides."""

    left: SideProfile
    """Mapping for the left glove and hand."""
    right: SideProfile
    """Mapping for the right glove and hand."""

    def for_side(self, side: Side) -> SideProfile:
        """Return the mapping for ``side``."""
        return self.left if Side(side) is Side.LEFT else self.right

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> Profile:
        """Read and validate a TOML profile. Raises ``ProfileError`` that names the bad key."""
        return cls._parse(Path(path).read_text(encoding="utf-8"), os.fspath(path))

    @classmethod
    def default(cls) -> Profile:
        """Load the profile shipped with the package."""
        text = (
            resources.files("proception_hand_manus")
            .joinpath("profiles")
            .joinpath("default.toml")
            .read_text(encoding="utf-8")
        )
        return cls._parse(text, "default.toml")

    def to_toml(self, comment: str = "") -> str:
        """Return the profile as TOML in the format of the packaged profile. :meth:`load` reads it back equal.

        Each line of ``comment`` becomes a ``#`` line at the top.
        """
        lines = [f"# {line}".rstrip() for line in comment.splitlines()]
        for name in ("left", "right"):
            side = getattr(self, name)
            lines += ["", f"[{name}]"]
            for key in _MATRIX_FIELDS:
                lines.append(f"{key} = [")
                lines += [f"    [{', '.join(_toml_cell(key, value) for value in row)}]," for row in getattr(side, key)]
                lines.append("]")
            lines += [f"{key} = {getattr(side, key)!r}" for key in ("thumb_dip_gain", *_GATE_FIELDS)]
        return "\n".join(lines).lstrip("\n") + "\n"

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], source: str = "profile") -> Profile:
        """Validate a parsed profile with ``left`` and ``right`` tables. ``source`` prefixes error messages."""
        _exact_keys(data, ("left", "right"), source, "")
        sides = {}
        for name in ("left", "right"):
            table = data[name]
            if not isinstance(table, Mapping):
                raise ProfileError(f"{source}: {name} must be a table, got {table!r}")
            _exact_keys(table, _SIDE_KEYS, source, f"{name}.")
            try:
                sides[name] = SideProfile(**table)
            except ProfileError as error:
                raise ProfileError(f"{source}: {name}.{error}") from None
        return cls(**sides)

    @classmethod
    def _parse(cls, text: str, source: str) -> Profile:
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            raise ProfileError(f"{source}: not valid TOML: {error}") from None
        return cls.from_mapping(data, source)


def _toml_cell(key: str, value: float) -> str:
    return str(int(value)) if key == "direction" else repr(value)


def _exact_keys(table: Mapping[str, Any], allowed: Sequence[str], source: str, prefix: str) -> None:
    unknown = [key for key in table if key not in allowed]
    if unknown:
        raise ProfileError(f"{source}: unknown key {prefix}{unknown[0]} (allowed: {', '.join(allowed)})")
    missing = [key for key in allowed if key not in table]
    if missing:
        raise ProfileError(f"{source}: missing key {prefix}{missing[0]}")


def _ergonomics(values: Sequence[float]) -> tuple[float, ...]:
    try:
        items = tuple(values)
    except TypeError:
        raise ValueError(f"ergonomics_deg must be a sequence of {JOINT_COUNT} numbers, got {values!r}") from None
    if len(items) != JOINT_COUNT:
        raise ValueError(f"ergonomics_deg must have {JOINT_COUNT} values, got {len(items)}")
    for index, value in enumerate(items):
        if not _is_number(value):
            raise ValueError(f"ergonomics_deg[{index}] must be a number, got {value!r}")
        if not math.isfinite(value):
            raise ValueError(f"ergonomics_deg[{index}] must be finite, got {value!r}")
    return tuple(float(value) for value in items)


def retarget(ergonomics_deg: Sequence[float], params: SideProfile) -> tuple[float, ...]:
    """Map one glove's 20 Manus ergonomics angles to 20 hand joint angles.

    ``ergonomics_deg`` is in degrees, finger-major (thumb, index, middle, ring, pinky), each finger as
    (spread, MCP stretch, PIP stretch, DIP stretch), the order of the Manus ergonomics data for one hand.
    The result is in radians, in SDK joint order (see ``JOINT_NAMES``). ``thumb_abd`` follows the thumb
    CMC spread, ``thumb_mcp`` and ``thumb_pip`` both follow the thumb CMC stretch, ``thumb_dip`` follows the thumb
    IP stretch, and the thumb MCP stretch is not used.
    The result is not limited above; apply ``JointLimits.clamp`` before sending it to a hand.
    Raises ``ValueError`` unless the input is exactly 20 finite numbers.
    """
    q = _ergonomics(ergonomics_deg)
    offset = params.offset_deg
    angles_deg = [
        q[0] + offset[0][0],
        q[1] + offset[0][1],
        q[1] + offset[0][2],
        params.thumb_dip_gain * (q[3] + offset[0][3]),
    ]
    for finger in range(1, len(FINGERS)):
        abd_deg, mcp_deg, pip_deg, dip_deg = (q[4 * finger + joint] + offset[finger][joint] for joint in range(4))
        gate_deg = params.pinky_dip_gate_deg if finger == len(FINGERS) - 1 else params.finger_dip_gate_deg
        angles_deg += [abd_deg, mcp_deg, pip_deg, dip_deg if pip_deg >= gate_deg else 0.0]

    angles_rad = []
    for index, angle_deg in enumerate(angles_deg):
        finger, joint = divmod(index, 4)
        angle_rad = math.radians(angle_deg) * params.calibration[finger][joint] * params.direction[finger][joint]
        signed = finger >= 1 and joint == 0
        angles_rad.append(angle_rad if signed or angle_rad >= 0.0 else 0.0)
    return tuple(angles_rad)
