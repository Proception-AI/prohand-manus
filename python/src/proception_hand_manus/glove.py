"""Manus glove input: runs the ``manus-bridge`` program and keeps the newest frame of each glove."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

from .joints import JOINT_COUNT, Side

BRIDGE_ENV_VAR = "PROCEPTION_MANUS_BRIDGE"
"""Environment variable that overrides the path of the ``manus-bridge`` program (all modes)."""


PICK_TIMEOUT_S = 2.0
"""How long a picked glove may send nothing while other gloves of its side send data."""

_MANUS_LOG_RECORD = re.compile(r"\[\d{4}-\d{2}-\d{2} [\d:.]+\] \[(\w+)\]")
_QUIET_MANUS_LEVELS = frozenset({"trace", "debug", "info"})


class ManusMode(str, Enum):
    """How the bridge reaches the gloves."""

    LOCAL = "local"
    """Manus Core runs on this computer."""
    REMOTE = "remote"
    """Manus Core runs on another computer on the network."""
    INTEGRATED = "integrated"
    """No Manus Core: the bridge talks to the Manus dongle itself."""


class GloveError(RuntimeError):
    """The glove bridge failed or sent data this package cannot read."""


@dataclass(frozen=True)
class GloveFrame:
    """One ergonomics sample of one glove.

    ``ergonomics_deg`` holds the 20 Manus ergonomics angles of that glove in degrees.
    ``received_ns`` is ``time.monotonic_ns()`` when the sample arrived.
    """

    side: Side
    glove_id: int
    ergonomics_deg: tuple[float, ...]
    received_ns: int


@dataclass(frozen=True)
class GloveInfo:
    """One glove that Manus reports."""

    side: Side
    glove_id: int


@dataclass(frozen=True)
class BridgeEvent:
    """A connection event from the bridge: ``connected`` or ``disconnected``."""

    name: str


def parse_line(line: str, received_ns: int) -> GloveFrame | GloveInfo | BridgeEvent:
    """Parse one stdout line of ``manus-bridge``. Raise :class:`GloveError` on any malformed line."""
    try:
        return _parse_line(line, received_ns)
    except (OverflowError, RecursionError) as error:
        raise GloveError(f"bridge sent a line this package cannot read: {line[:200]!r}") from error


def _parse_line(line: str, received_ns: int) -> GloveFrame | GloveInfo | BridgeEvent:
    try:
        message = json.loads(line)
    except json.JSONDecodeError as error:
        raise GloveError(f"bridge sent a line that is not JSON: {line!r}") from error
    if not isinstance(message, dict):
        raise GloveError(f"bridge sent a line that is not a JSON object: {line!r}")

    event = message.get("event")
    if event in ("connected", "disconnected"):
        return BridgeEvent(event)
    if event == "glove":
        return GloveInfo(side=_parse_side(message, line), glove_id=_parse_glove_id(message, line))
    if event is not None:
        raise GloveError(f"bridge sent an unknown event {event!r}")

    values = message.get("ergonomics_deg")
    if not isinstance(values, list) or len(values) != JOINT_COUNT:
        raise GloveError(f"bridge frame must hold {JOINT_COUNT} ergonomics_deg values: {line!r}")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        raise GloveError(f"bridge frame holds a value that is not a finite number: {line!r}")
    return GloveFrame(
        side=_parse_side(message, line),
        glove_id=_parse_glove_id(message, line),
        ergonomics_deg=tuple(float(v) for v in values),
        received_ns=received_ns,
    )


def _parse_side(message: dict[str, object], line: str) -> Side:
    try:
        return Side(message.get("side"))
    except ValueError:
        raise GloveError(f"bridge line has no valid side: {line!r}") from None


def _parse_glove_id(message: dict[str, object], line: str) -> int:
    glove_id = message.get("glove_id")
    if not isinstance(glove_id, int) or isinstance(glove_id, bool) or glove_id < 0:
        raise GloveError(f"bridge line has no valid glove_id: {line!r}")
    return glove_id


def find_bridge(mode: ManusMode, explicit_path: Path | None = None) -> Path:
    """Find the ``manus-bridge`` program: ``explicit_path``, then ``$PROCEPTION_MANUS_BRIDGE``, then ``PATH``.

    One program serves every mode, so ``mode`` does not change the result.
    """
    if explicit_path is not None:
        path = explicit_path
    elif env_path := os.environ.get(BRIDGE_ENV_VAR):
        path = Path(env_path)
    else:
        found = shutil.which("manus-bridge")
        if found is None:
            raise GloveError(
                "cannot find manus-bridge on PATH. Build it (see bridge/README.md), "
                f"or set {BRIDGE_ENV_VAR} to its path."
            )
        path = Path(found)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise GloveError(f"glove bridge {path} is not an executable file")
    return path.resolve()


def bridge_command(bridge: Path, mode: ManusMode, host_index: int) -> list[str]:
    """Build the bridge command line. ``host_index`` is used only in remote and local mode."""
    if host_index < 0:
        raise ValueError(f"host_index must be 0 or more, not {host_index}")
    if mode is ManusMode.INTEGRATED:
        return [str(bridge), "--mode", mode.value]
    return [str(bridge), "--mode", mode.value, "--host-index", str(host_index)]


def visible_bridge_log(lines: Iterable[str]) -> Iterator[str]:
    """Drop the Manus SDK log records at info, debug and trace level, with their continuation lines.

    Manus warnings and errors and the bridge's own lines stay.
    """
    quiet = False
    for line in lines:
        record = _MANUS_LOG_RECORD.match(line)
        if record is not None:
            quiet = record[1] in _QUIET_MANUS_LEVELS
        elif not (line[:1].isspace() or line.startswith("}")):
            quiet = False
        if not quiet:
            yield line


class FrameSource(Protocol):
    """Anything that gives the newest glove frame per side. :class:`GloveSource` is the real one."""

    def latest(self, side: Side) -> GloveFrame | None:
        """Return the newest frame of the glove on ``side``, or ``None`` before the first one."""
        ...

    def check(self) -> None:
        """Raise :class:`GloveError` if the source has failed for good."""
        ...


class GloveSource:
    """Runs the glove bridge as a child process and keeps the newest frame of each side.

    Frames of sides not in ``sides`` are dropped. ``glove_ids`` picks one glove for a side.
    A side without a pick accepts one glove only:
    when Manus reports a second glove on that side, :meth:`check` raises :class:`GloveError`
    with the IDs, so frames of two gloves never mix. Use it as a context manager.
    The bridge's log goes to this process's stderr, without the lines that :func:`visible_bridge_log` drops.
    """

    def __init__(
        self,
        command: Sequence[str],
        glove_ids: Mapping[Side, int] | None = None,
        sides: Iterable[Side] = tuple(Side),
    ) -> None:
        if not command:
            raise ValueError("command must not be empty")
        self._command = list(command)
        self._sides = frozenset(sides)
        self._glove_ids = dict(glove_ids or {})
        for side, glove_id in self._glove_ids.items():
            if glove_id < 0:
                raise ValueError(f"{side.value} glove ID must be 0 or more, not {glove_id}")
        self._seen_ids: dict[Side, set[int]] = {side: set() for side in Side}
        self._unpicked_since_ns: dict[Side, dict[int, int]] = {side: {} for side in Side}
        self._lock = threading.Lock()
        self._latest: dict[Side, GloveFrame] = {}
        self._connected = False
        self._failure: GloveError | None = None
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._log_forwarder: threading.Thread | None = None

    def __enter__(self) -> GloveSource:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def start(self) -> None:
        """Start the bridge and the thread that reads it."""
        if self._process is not None:
            raise RuntimeError("GloveSource is already started")
        self._process = subprocess.Popen(
            self._command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            errors="replace",
            bufsize=1,
        )
        self._reader = threading.Thread(target=self._read, name="glove-bridge-reader", daemon=True)
        self._reader.start()
        self._log_forwarder = threading.Thread(target=self._forward_log, name="glove-bridge-log", daemon=True)
        self._log_forwarder.start()

    def close(self) -> None:
        """Stop the bridge. Safe to call more than once."""
        process = self._process
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for thread in (self._reader, self._log_forwarder):
            if thread is not None:
                thread.join(timeout=1.0)

    @property
    def connected(self) -> bool:
        """True after the bridge reports a connection to Manus, until it reports a disconnect."""
        with self._lock:
            return self._connected

    def latest(self, side: Side) -> GloveFrame | None:
        """Return the newest frame of the glove on ``side``, or ``None`` before the first one."""
        with self._lock:
            return self._latest.get(side)

    def check(self) -> None:
        """Raise :class:`GloveError` if the bridge has stopped or sent bad data, or if a picked glove
        sends nothing for :data:`PICK_TIMEOUT_S` while other gloves of that side do."""
        with self._lock:
            if self._failure is not None:
                raise self._failure
            now_ns = time.monotonic_ns()
            for side, picked in self._glove_ids.items():
                others = self._unpicked_since_ns[side]
                if side in self._latest or not others:
                    continue
                if now_ns - min(others.values()) > PICK_TIMEOUT_S * 1e9:
                    ids = ", ".join(str(i) for i in sorted(others))
                    raise GloveError(
                        f"no data from the {side.value} glove {picked}. Manus reports {side.value} glove IDs {ids}."
                    )

    def _read(self) -> None:
        process = self._process
        assert process is not None and process.stdout is not None
        try:
            for line in process.stdout:
                if not line.strip():
                    continue
                item = parse_line(line, time.monotonic_ns())
                if isinstance(item, GloveFrame):
                    self._accept(item)
                elif isinstance(item, BridgeEvent):
                    with self._lock:
                        self._connected = item.name == "connected"
            code = process.wait()
            self._fail(GloveError(f"glove bridge stopped with exit code {code}"))
        except GloveError as error:
            self._fail(error)
        except Exception as error:
            self._fail(GloveError(f"cannot read the glove bridge: {error}"))

    def _forward_log(self) -> None:
        process = self._process
        assert process is not None and process.stderr is not None
        for line in visible_bridge_log(process.stderr):
            sys.stderr.write(line)
            sys.stderr.flush()

    def _accept(self, frame: GloveFrame) -> None:
        if frame.side not in self._sides:
            return
        picked = self._glove_ids.get(frame.side)
        if picked is not None and frame.glove_id != picked:
            with self._lock:
                self._unpicked_since_ns[frame.side].setdefault(frame.glove_id, frame.received_ns)
            return
        with self._lock:
            seen = self._seen_ids[frame.side]
            seen.add(frame.glove_id)
            if len(seen) > 1:
                ids = ", ".join(str(i) for i in sorted(seen))
                side = frame.side.value
                raise GloveError(
                    f"Manus reports more than one {side} glove (IDs {ids}). Pick one with --{side}-glove ID."
                )
            self._latest[frame.side] = frame

    def _fail(self, error: GloveError) -> None:
        with self._lock:
            self._connected = False
            if self._failure is None:
                self._failure = error


def list_gloves(bridge: Path, mode: ManusMode, host_index: int, timeout_s: float = 30.0) -> list[GloveInfo]:
    """Ask the bridge which gloves Manus reports."""
    command = [*bridge_command(bridge, mode, host_index), "--list"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout_s, check=False)
    except subprocess.TimeoutExpired:
        raise GloveError(f"glove bridge did not answer within {timeout_s:.0f} s") from None
    if result.returncode != 0:
        raise GloveError(f"glove bridge failed (exit code {result.returncode}): {result.stderr.strip()}")
    gloves: list[GloveInfo] = []
    for line in result.stdout.splitlines():
        if line.strip():
            item = parse_line(line, time.monotonic_ns())
            if isinstance(item, GloveInfo):
                gloves.append(item)
    return gloves
