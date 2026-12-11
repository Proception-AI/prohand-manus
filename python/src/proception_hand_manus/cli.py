"""Command line: ``proception-hand-manus gloves | monitor | teleop | calibrate``."""

from __future__ import annotations

import argparse
import logging
import math
import shlex
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from datetime import date
from pathlib import Path

from . import __version__
from .calibration import STILL_LIMIT_DEG, CalibrationPose, CalibrationResult, PoseReading, fit_profile
from .glove import FrameSource, GloveError, GloveSource, ManusMode, bridge_command, find_bridge, list_gloves
from .hand import HandEndpoints, HandError, HandLink, HandSettings, default_node
from .joints import JOINT_NAMES, Side, parse_sides
from .limits import limits_for
from .retarget import Profile, retarget
from .session import SessionSettings, SideTick, TeleopSession

log = logging.getLogger("proception_hand_manus")

ATTRIBUTION = "Powered by Manus"
"""Shown in ``--help`` and printed to stderr when a command starts. The Manus licence requires it."""

RECORD_S = 2.0
"""How long ``calibrate`` records each pose."""
SETTLE_S = 1.5
"""Time after Enter for the person to make the pose, before ``calibrate`` records."""
GLOVE_WAIT_S = 20.0
"""How long ``calibrate`` waits for the first frame of each glove."""
MIN_POSE_FRAMES = 10
"""Fewest frames of one glove in one recorded pose."""
_POLL_S = 0.005


def main(argv: list[str] | None = None) -> int:
    """Entry point of the ``proception-hand-manus`` command."""
    args = _parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    print(ATTRIBUTION, file=sys.stderr, flush=True)
    try:
        return int(args.run(args))
    except (GloveError, HandError, ValueError, OSError) as error:
        log.error("%s", error)
        return 1
    except KeyboardInterrupt:
        log.info("stopped")
        return 130


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proception-hand-manus",
        description=f"Teleoperate ProHand Gen2 Power hands with Manus gloves. {ATTRIBUTION}.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-v", "--verbose", action="store_true", help="print debug logs")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    gloves = commands.add_parser("gloves", help="list the gloves that Manus reports")
    _add_glove_arguments(gloves)
    gloves.set_defaults(run=_run_gloves)

    monitor = commands.add_parser("monitor", help="print the hand joint targets from the gloves; no hand moves")
    _add_glove_arguments(monitor)
    monitor.add_argument("--hands", default="both", help="left, right or both (default both)")
    monitor.add_argument("--profile", type=Path, help="mapping profile TOML (default: the packaged one)")
    _add_glove_pick_arguments(monitor)
    monitor.set_defaults(run=_run_monitor)

    teleop = commands.add_parser("teleop", help="drive the hands from the gloves")
    _add_glove_arguments(teleop)
    teleop.add_argument("--hands", required=True, help="left, right or both")
    teleop.add_argument("--profile", type=Path, help="mapping profile TOML (default: the packaged one)")
    _add_glove_pick_arguments(teleop)
    teleop.add_argument(
        "--left-driver",
        default=default_node(Side.LEFT),
        help="left hand driver: its --node name, or HOST:PORT of its TCP status port (default hand-left)",
    )
    teleop.add_argument(
        "--right-driver",
        default=default_node(Side.RIGHT),
        help="right hand driver: its --node name, or HOST:PORT of its TCP status port (default hand-right)",
    )
    teleop.add_argument("--rate-hz", type=float, default=SessionSettings.rate_hz, help="command rate (default 50)")
    teleop.add_argument(
        "--torque",
        type=float,
        default=HandSettings.torque,
        help="finger torque, more than 0 and at most 1 (default 0.5)",
    )
    teleop.add_argument(
        "--velocity-saturation",
        type=float,
        default=HandSettings.velocity_saturation,
        help="finger speed cap, more than 0 and at most 1 (default 1.0)",
    )
    teleop.add_argument("--yes", action="store_true", help="start at once, without the Enter prompt")
    teleop.set_defaults(run=_run_teleop)

    calibrate = commands.add_parser(
        "calibrate", help="make a mapping profile for one person from four held poses; no hand moves"
    )
    _add_glove_arguments(calibrate)
    calibrate.add_argument("--hands", required=True, help="left, right or both")
    calibrate.add_argument(
        "--out", type=Path, default=Path("my_profile.toml"), help="profile to write (default my_profile.toml)"
    )
    calibrate.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    calibrate.add_argument(
        "--base", type=Path, help="profile that gives the values that are not fitted (default: the packaged one)"
    )
    _add_glove_pick_arguments(calibrate)
    calibrate.set_defaults(run=_run_calibrate)
    return parser


def _add_glove_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--manus-mode",
        type=ManusMode,
        choices=list(ManusMode),
        metavar="{local,remote,integrated}",
        default=ManusMode.LOCAL,
        help="local: Manus Core on this PC (default); remote: Core on the network; integrated: no Core",
    )
    parser.add_argument(
        "--host-index", type=int, default=0, help="which Manus Core host to use, in local and remote mode (default 0)"
    )
    parser.add_argument("--bridge", type=Path, help="path of the manus-bridge program (default: from PATH)")


def _add_glove_pick_arguments(parser: argparse.ArgumentParser) -> None:
    for side in Side:
        parser.add_argument(
            f"--{side.value}-glove",
            type=int,
            metavar="ID",
            help=f"use the {side.value} glove with this ID (see the gloves command); needed when Manus has several",
        )


def _glove_source(args: argparse.Namespace) -> GloveSource:
    bridge = find_bridge(args.manus_mode, args.bridge)
    picks = {side: getattr(args, f"{side.value}_glove") for side in Side}
    glove_ids = {side: glove_id for side, glove_id in picks.items() if glove_id is not None}
    return GloveSource(bridge_command(bridge, args.manus_mode, args.host_index), glove_ids, parse_sides(args.hands))


def _run_gloves(args: argparse.Namespace) -> int:
    bridge = find_bridge(args.manus_mode, args.bridge)
    gloves = list_gloves(bridge, args.manus_mode, args.host_index)
    if not gloves:
        log.warning("Manus reports no gloves")
        return 1
    for glove in gloves:
        print(f"{glove.side.value:5s}  glove id {glove.glove_id}")
    return 0


def _run_monitor(args: argparse.Namespace) -> int:
    sides = parse_sides(args.hands)
    profile = Profile.load(args.profile) if args.profile else Profile.default()
    with _stop_on_signals() as stop, _glove_source(args) as gloves:
        while not stop.is_set():
            gloves.check()
            lines = []
            for side in sides:
                frame = gloves.latest(side)
                if frame is None:
                    lines.append(f"{side.value:5s}  no data")
                    continue
                age_ms = (time.monotonic_ns() - frame.received_ns) / 1e6
                target = limits_for(side).clamp(retarget(frame.ergonomics_deg, profile.for_side(side)))
                degrees = " ".join(f"{math.degrees(a):6.1f}" for a in target)
                lines.append(f"{side.value:5s}  age {age_ms:6.0f} ms  deg {degrees}")
            print("\n".join(lines), flush=True)
            stop.wait(0.5)
    return 0


def _run_teleop(args: argparse.Namespace) -> int:
    sides = parse_sides(args.hands)
    profile = Profile.load(args.profile) if args.profile else Profile.default()
    settings = SessionSettings(rate_hz=args.rate_hz)
    hand_settings = HandSettings(torque=args.torque, velocity_saturation=args.velocity_saturation)
    endpoints = {
        side: HandEndpoints.parse(args.left_driver if side is Side.LEFT else args.right_driver) for side in sides
    }
    if not args.yes and not sys.stdin.isatty():
        raise ValueError("teleop waits for Enter before it starts; without a terminal, add --yes")

    with _interrupt_once(), ExitStack() as stack:
        gloves = stack.enter_context(_glove_source(args))
        hands = {side: stack.enter_context(HandLink(side, endpoints[side], hand_settings)) for side in sides}
        stack.callback(_ignore_stop_signals)
        log.info("hands ready: %s", ", ".join(side.value for side in sides))
        if not args.yes:
            input("Put your hands in a relaxed open pose, then press Enter to start. Ctrl-C stops. ")
        session = TeleopSession(gloves, hands, profile, settings)
        with _stop_on_signals() as stop:
            log.info("teleop running at %.0f Hz", settings.rate_hz)
            session.run(stop, on_tick=_status_printer() if args.verbose else None)
    log.info("teleop stopped; streaming is off")
    return 0


def _run_calibrate(args: argparse.Namespace) -> int:
    sides = parse_sides(args.hands)
    base = Profile.load(args.base) if args.base else Profile.default()
    out: Path = args.out
    if out.is_dir():
        raise ValueError(
            f"{out} is a folder. Give the path of the profile file, for example {out / 'my_profile.toml'}."
        )
    if out.exists() and not args.force:
        raise ValueError(f"{out} exists. Add --force to overwrite it, or give another --out.")
    if not out.parent.is_dir():
        raise ValueError(f"cannot write {out}: the folder {out.parent} does not exist")
    if not sys.stdin.isatty():
        raise ValueError("calibrate waits for Enter at each pose; run it in a terminal")

    _print_pose_list(sides)
    poses: dict[Side, dict[CalibrationPose, tuple[float, ...]]] = {side: {} for side in sides}
    with _interrupt_once(), _glove_source(args) as gloves:
        _wait_for_gloves(gloves, sides)
        for number, pose in enumerate(CalibrationPose, start=1):
            for side, reading in _record_pose(gloves, sides, number, pose).items():
                poses[side][pose] = reading.median_deg
    result = fit_profile(poses, base)
    for warning in result.warnings:
        log.warning("%s", warning)
    with out.open("w" if args.force else "x", encoding="utf-8") as file:
        file.write(result.profile.to_toml(_profile_comment(sides, args.base)))
    _print_fit(result, out)
    _print_next_commands(args, out)
    return 0


def _hands_text(sides: Sequence[Side]) -> str:
    return "both hands" if len(sides) == 2 else f"the {sides[0].value} hand"


def _print_pose_list(sides: Sequence[Side]) -> None:
    print(f"Calibration: hold {len(CalibrationPose)} poses with {_hands_text(sides)}. No hand moves.")
    for number, pose in enumerate(CalibrationPose, start=1):
        print(f"  {number}. {pose.label}: {pose.instruction}")
    print("For each pose: press Enter, make the pose, and keep still until you see 'done'. Ctrl-C stops.", flush=True)


def _wait_for_gloves(gloves: FrameSource, sides: Sequence[Side]) -> None:
    deadline = time.monotonic() + GLOVE_WAIT_S
    while True:
        gloves.check()
        missing = [side.value for side in sides if gloves.latest(side) is None]
        if not missing:
            return
        if time.monotonic() > deadline:
            raise GloveError(
                f"no data from the {' and '.join(missing)} glove after {GLOVE_WAIT_S:g} s. "
                "Check that the glove is on and calibrated in Manus Core."
            )
        time.sleep(0.05)


def _record_pose(
    gloves: FrameSource, sides: Sequence[Side], number: int, pose: CalibrationPose
) -> dict[Side, PoseReading]:
    print(f"\nPose {number} of {len(CalibrationPose)}, {pose.label}: {pose.instruction}", flush=True)
    while True:
        input("Press Enter, then make the pose. ")
        time.sleep(SETTLE_S)
        print("Recording. Keep still.", flush=True)
        readings = {side: PoseReading.from_frames(frames) for side, frames in _record(gloves, sides).items()}
        print("done", flush=True)
        moving = [side for side, reading in readings.items() if not reading.still]
        if not moving:
            return readings
        for side in moving:
            reading = readings[side]
            print(
                f"The {side.value} hand was not still: its {reading.widest_angle} angle moved "
                f"{reading.spread_deg:.1f} deg (limit {STILL_LIMIT_DEG:g}). Do pose {number} again.",
                flush=True,
            )


def _record(gloves: FrameSource, sides: Sequence[Side]) -> dict[Side, list[tuple[float, ...]]]:
    start_ns = time.monotonic_ns()
    end_ns = start_ns + int(RECORD_S * 1e9)
    frames: dict[Side, list[tuple[float, ...]]] = {side: [] for side in sides}
    last_ns = dict.fromkeys(sides, start_ns - 1)
    while time.monotonic_ns() < end_ns:
        gloves.check()
        for side in sides:
            frame = gloves.latest(side)
            if frame is not None and frame.received_ns > last_ns[side]:
                frames[side].append(frame.ergonomics_deg)
                last_ns[side] = frame.received_ns
        time.sleep(_POLL_S)
    for side, items in frames.items():
        if len(items) < MIN_POSE_FRAMES:
            raise GloveError(
                f"only {len(items)} frames from the {side.value} glove in {RECORD_S:g} s. "
                "Check that the glove is on and connected."
            )
    return frames


def _profile_comment(sides: Sequence[Side], base_path: Path | None) -> str:
    base = str(base_path) if base_path else "the packaged profile"
    lines = [
        f"Made by proception-hand-manus calibrate on {date.today().isoformat()}.",
        f"Poses: {', '.join(pose.value for pose in CalibrationPose)}. "
        f"Calibrated: {', '.join(side.value for side in sides)}. Base profile: {base}.",
        "Each matrix: rows thumb, index, middle, ring, pinky; columns abd, mcp, pip, dip.",
        "Per joint: radians(glove_deg + offset_deg) * calibration * direction.",
    ]
    return "\n".join(lines)


def _print_fit(result: CalibrationResult, out: Path) -> None:
    print(f"\nWrote {out}.")
    print("method: fit = from your poses; offset = offset from your Open pose, gain from the base profile;")
    print("        base = all from the base profile (the glove moved too little).")
    print(f"{'side':6s} {'joint':11s} {'method':6s} {'offset_deg':>10s} {'calibration':>11s} {'direction':>9s}")
    for fit in result.joints:
        print(
            f"{fit.side.value:6s} {fit.joint:11s} {fit.method.value:6s} "
            f"{fit.offset_deg:10.2f} {fit.calibration:11.4f} {fit.direction:+9d}"
        )


def _print_next_commands(args: argparse.Namespace, out: Path) -> None:
    common = ["--hands", args.hands, *_glove_options(args), "--profile", str(out)]
    print("\nNext, check the profile with no hand moving, then drive the hands at low torque:")
    print("  " + shlex.join(["proception-hand-manus", "monitor", *common]))
    print("  " + shlex.join(["proception-hand-manus", "teleop", *common, "--torque", "0.3"]), flush=True)


def _glove_options(args: argparse.Namespace) -> list[str]:
    options = []
    if args.manus_mode is not ManusMode.LOCAL:
        options += ["--manus-mode", args.manus_mode.value]
    if args.host_index != 0 or args.manus_mode is ManusMode.REMOTE:
        options += ["--host-index", str(args.host_index)]
    if args.bridge is not None:
        options += ["--bridge", str(args.bridge)]
    for side in Side:
        glove_id = getattr(args, f"{side.value}_glove")
        if glove_id is not None:
            options += [f"--{side.value}-glove", str(glove_id)]
    return options


def _status_printer():
    last_print = [0.0]

    def print_status(ticks: dict[Side, SideTick]) -> None:
        now = time.monotonic()
        if now - last_print[0] < 1.0:
            return
        last_print[0] = now
        for side, tick in ticks.items():
            if tick.target_rad is None:
                log.debug("%s %s", side.value, tick.state.value)
            else:
                pairs = ", ".join(
                    f"{n} {math.degrees(a):.0f}" for n, a in zip(JOINT_NAMES, tick.target_rad, strict=True)
                )
                log.debug("%s %s: %s", side.value, tick.state.value, pairs)

    return print_status


@contextmanager
def _stop_on_signals() -> Iterator[threading.Event]:
    """Yield an Event that SIGINT and SIGTERM set; put the old handlers back on exit."""
    stop = threading.Event()

    def handle(_signum: int, _frame: object) -> None:
        stop.set()

    with _signal_handlers({signal.SIGINT: handle, signal.SIGTERM: handle}):
        yield stop


@contextmanager
def _interrupt_once() -> Iterator[None]:
    """Turn the first SIGINT or SIGTERM into KeyboardInterrupt, and ignore the later ones until the end of the block.

    The hands that are open then close, also when the user presses Ctrl-C again, so no hand keeps streaming.
    """

    def handle(_signum: int, _frame: object) -> None:
        _ignore_stop_signals()
        raise KeyboardInterrupt

    with _signal_handlers({signal.SIGINT: handle, signal.SIGTERM: handle}):
        yield


def _ignore_stop_signals() -> None:
    """Ignore SIGINT and SIGTERM while the hands close, so a second Ctrl-C cannot leave a hand streaming."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)


@contextmanager
def _signal_handlers(handlers: dict[signal.Signals, Callable[[int, object], None]]) -> Iterator[None]:
    """Install ``handlers``; on exit put back the SIGINT and SIGTERM handlers that were there before."""
    saved = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    for number, handler in handlers.items():
        signal.signal(number, handler)
    try:
        yield
    finally:
        for number, handler in saved.items():
            signal.signal(number, handler)


if __name__ == "__main__":
    sys.exit(main())
