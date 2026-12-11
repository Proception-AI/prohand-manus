"""The teleoperation loop: glove frames in, safe finger targets out, for one or two hands."""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from .glove import FrameSource
from .hand import HandSink
from .joints import JOINT_COUNT, Side
from .limits import JointLimits, limits_for
from .retarget import Profile, retarget

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SessionSettings:
    """Loop timing and motion limits.

    A glove frame older than ``hold_after_s`` is stale: the hand holds its last target.
    ``max_joint_speed_rad_s`` caps how fast any target may move, so the hand never jumps
    when the glove comes back after a dropout or sends a spike.
    """

    rate_hz: float = 50.0
    hold_after_s: float = 0.1
    max_joint_speed_rad_s: float = 4.0

    def __post_init__(self) -> None:
        if not 1.0 <= self.rate_hz <= 200.0:
            raise ValueError(f"rate_hz must be in [1, 200], not {self.rate_hz}")
        if not 0.0 < self.hold_after_s < math.inf:
            raise ValueError(f"hold_after_s must be positive, not {self.hold_after_s}")
        if not 0.0 < self.max_joint_speed_rad_s < math.inf:
            raise ValueError(f"max_joint_speed_rad_s must be positive, not {self.max_joint_speed_rad_s}")


class SideState(str, Enum):
    """What one hand does in a tick."""

    WAITING = "waiting"
    """No glove frame yet: nothing is sent."""
    FOLLOWING = "following"
    """A fresh glove frame drives the hand."""
    HOLDING = "holding"
    """The glove frame is stale: the last target is sent again."""


@dataclass(frozen=True)
class SideTick:
    """The result of one tick for one hand."""

    state: SideState
    target_rad: tuple[float, ...] | None


def step_toward(current: Sequence[float], goal: Sequence[float], max_step: float) -> tuple[float, ...]:
    """Move each value of ``current`` toward ``goal`` by at most ``max_step``."""
    return tuple(c + max(-max_step, min(max_step, g - c)) for c, g in zip(current, goal, strict=True))


class _SideChannel:
    def __init__(self, side: Side, hand: HandSink, profile: Profile, limits: JointLimits) -> None:
        self.side = side
        self.hand = hand
        self.side_profile = profile.for_side(side)
        self.limits = limits
        self.last_target_rad: tuple[float, ...] | None = None
        self.last_frame_ns: int | None = None

    def tick(self, gloves: FrameSource, now_ns: int, settings: SessionSettings, max_step_rad: float) -> SideTick:
        frame = gloves.latest(self.side)
        fresh = frame is not None and (now_ns - frame.received_ns) <= settings.hold_after_s * 1e9
        if frame is None or not fresh:
            if self.last_target_rad is None:
                return SideTick(SideState.WAITING, None)
            self.hand.send(self.last_target_rad)
            return SideTick(SideState.HOLDING, self.last_target_rad)

        mapped = retarget(frame.ergonomics_deg, self.side_profile)
        if len(mapped) != JOINT_COUNT or not _all_finite(mapped):
            raise RuntimeError(f"{self.side.value} mapping did not give {JOINT_COUNT} finite angles: {mapped}")
        goal = self.limits.clamp(mapped)
        start = self.last_target_rad or self._start_pose(goal)
        target = self.limits.clamp(step_toward(start, goal, max_step_rad))
        if not _all_finite(target):
            raise RuntimeError(f"{self.side.value} target is not finite: {target}")
        self.hand.send(target)
        self.last_target_rad = target
        self.last_frame_ns = frame.received_ns
        return SideTick(SideState.FOLLOWING, target)

    def _start_pose(self, goal: tuple[float, ...]) -> tuple[float, ...]:
        observed = self.hand.observed_rad()
        if observed is None or len(observed) != JOINT_COUNT or not _all_finite(observed):
            return goal
        return self.limits.clamp(observed)


def _all_finite(values: Sequence[float]) -> bool:
    return all(math.isfinite(v) for v in values)


class TeleopSession:
    """Drives one or two hands from the gloves of the same side.

    Call :meth:`run` for the real-time loop, or :meth:`tick` to step it yourself.
    """

    def __init__(
        self,
        gloves: FrameSource,
        hands: Mapping[Side, HandSink],
        profile: Profile | None = None,
        settings: SessionSettings | None = None,
        limits: Callable[[Side], JointLimits] = limits_for,
    ) -> None:
        if not hands:
            raise ValueError("hands must hold at least one side")
        self.gloves = gloves
        self.settings = settings or SessionSettings()
        profile = profile or Profile.default()
        self._channels = [_SideChannel(side, hand, profile, limits(side)) for side, hand in hands.items()]
        self._max_step_rad = self.settings.max_joint_speed_rad_s / self.settings.rate_hz

    @property
    def sides(self) -> tuple[Side, ...]:
        """The sides this session drives."""
        return tuple(channel.side for channel in self._channels)

    def tick(self, now_ns: int | None = None) -> dict[Side, SideTick]:
        """Run one tick: check the gloves and hands, then send one target to each hand."""
        now_ns = time.monotonic_ns() if now_ns is None else now_ns
        self.gloves.check()
        for channel in self._channels:
            channel.hand.check()
        return {
            channel.side: channel.tick(self.gloves, now_ns, self.settings, self._max_step_rad)
            for channel in self._channels
        }

    def run(
        self,
        stop: threading.Event | None = None,
        on_tick: Callable[[dict[Side, SideTick]], None] | None = None,
    ) -> None:
        """Run ticks at ``rate_hz`` until ``stop`` is set. Errors from gloves or hands end the loop."""
        stop = stop or threading.Event()
        period_ns = int(1e9 / self.settings.rate_hz)
        next_ns = time.monotonic_ns()
        last_states: dict[Side, SideState] = {}
        while not stop.is_set():
            ticks = self.tick()
            for side, result in ticks.items():
                if last_states.get(side) != result.state:
                    log.info("%s hand: %s", side.value, result.state.value)
                    last_states[side] = result.state
            if on_tick is not None:
                on_tick(ticks)
            next_ns += period_ns
            delay_ns = next_ns - time.monotonic_ns()
            if delay_ns > 0:
                stop.wait(delay_ns / 1e9)
            else:
                next_ns = time.monotonic_ns()
