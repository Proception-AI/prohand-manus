"""One Proception Hand, driven through the Proception Hand SDK (``prohand_sdk``)."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from .joints import FINGERS, JOINT_COUNT, Side

log = logging.getLogger(__name__)

_HANDEDNESS_CODE = {Side.LEFT: 1, Side.RIGHT: 2}
_HANDEDNESS_UNKNOWN = 0
_OBSERVED_FRAME_CLASS = "ObservedStateFrame"


class HandError(RuntimeError):
    """The hand or its driver failed, or it is not the hand that was asked for."""


@dataclass(frozen=True)
class HandEndpoints:
    """The four ZeroMQ endpoints of one hand driver (``prohand-headless-ipc-host``)."""

    command: str
    status: str
    hand_streaming: str
    wrist_streaming: str

    @classmethod
    def for_node(cls, node: str) -> HandEndpoints:
        """Endpoints of a driver started with ``--node <node>``."""
        if not node or "/" in node:
            raise ValueError(f"node must be a plain name, not {node!r}")
        return cls(
            command=f"ipc:///tmp/{node}-commands.ipc",
            status=f"ipc:///tmp/{node}-status.ipc",
            hand_streaming=f"ipc:///tmp/{node}-hand-streaming.ipc",
            wrist_streaming=f"ipc:///tmp/{node}-wrist-streaming.ipc",
        )

    @classmethod
    def for_tcp(cls, host: str, status_port: int) -> HandEndpoints:
        """Endpoints of a driver that serves TCP: status on ``status_port``, then command, hand and wrist streaming.

        The SDK defaults are status port 5561 for the left hand and 5571 for the right hand.
        """
        if not host or any(c in host for c in "/ \t\n"):
            raise ValueError(f"host must be a plain host name or IP address, not {host!r}")
        if not 1 <= status_port <= 65532:
            raise ValueError(f"status_port must be in [1, 65532], not {status_port}")
        return cls(
            command=f"tcp://{host}:{status_port + 1}",
            status=f"tcp://{host}:{status_port}",
            hand_streaming=f"tcp://{host}:{status_port + 2}",
            wrist_streaming=f"tcp://{host}:{status_port + 3}",
        )

    @classmethod
    def parse(cls, text: str) -> HandEndpoints:
        """Parse a driver address: a ``--node`` name, or ``HOST:STATUS_PORT`` for a TCP driver."""
        host, sep, port = text.rpartition(":")
        if not sep:
            return cls.for_node(text)
        if not port.isdigit():
            raise ValueError(f"driver address must be NODE or HOST:PORT, not {text!r}")
        return cls.for_tcp(host, int(port))


def default_node(side: Side) -> str:
    """Driver node name this package expects for ``side``: ``hand-left`` or ``hand-right``."""
    return f"hand-{side.value}"


@dataclass(frozen=True)
class HandSettings:
    """How a hand follows the glove.

    ``torque`` and ``velocity_saturation`` are normalized in (0, 1], as in ``send_hand_streams``.
    A ``velocity_saturation`` of 0 would mean the firmware default speed there, so it is not accepted.
    ``stream_connect_s`` is how long :meth:`HandLink.open` waits after it creates the SDK client:
    the SDK connects its hand-streaming socket about 2 s after that and drops targets sent before.
    """

    torque: float = 0.5
    velocity_saturation: float = 1.0
    heartbeat_timeout_s: float = 0.5
    connect_timeout_s: float = 5.0
    stream_connect_s: float = 2.2

    def __post_init__(self) -> None:
        if not 0.0 < self.torque <= 1.0:
            raise ValueError(f"torque must be in (0, 1], not {self.torque}")
        if not 0.0 < self.velocity_saturation <= 1.0:
            raise ValueError(f"velocity_saturation must be in (0, 1], not {self.velocity_saturation}")
        if not (0.0 < self.heartbeat_timeout_s < math.inf and 0.0 < self.connect_timeout_s < math.inf):
            raise ValueError("timeouts must be positive and finite")
        if not 0.0 <= self.stream_connect_s < math.inf:
            raise ValueError(f"stream_connect_s must be 0 or more, not {self.stream_connect_s}")


class HandSink(Protocol):
    """Anything that takes finger targets for one hand. :class:`HandLink` is the real one."""

    def send(self, angles_rad: Sequence[float]) -> None:
        """Send 20 finger joint targets in radians, SDK order."""
        ...

    def observed_rad(self) -> tuple[float, ...] | None:
        """Return the newest measured finger angles, or ``None`` if none arrived yet."""
        ...

    def check(self) -> None:
        """Raise :class:`HandError` if the hand stopped answering."""
        ...


def _default_client_factory(endpoints: HandEndpoints) -> Any:
    try:
        from prohand_sdk import ProHandClient  # pyright: ignore[reportMissingImports]
    except (ImportError, OSError) as error:
        raise HandError(
            f"the Proception Hand SDK Python package (prohand_sdk) is not installed or cannot load: {error}. "
            "Install it from the SDK release: pip install <sdk>/sdk/prohand_sdk/python"
        ) from error
    return ProHandClient(endpoints.command, endpoints.status, endpoints.hand_streaming, endpoints.wrist_streaming)


class HandLink:
    """Streams finger targets to one hand. Use it as a context manager.

    :meth:`open` waits for the driver, checks that the hand is on ``side``, turns streaming on,
    and waits for a valid measured finger pose. :meth:`close` turns streaming off.
    Errors of the Proception Hand SDK are raised as :class:`HandError`.
    """

    def __init__(
        self,
        side: Side,
        endpoints: HandEndpoints | None = None,
        settings: HandSettings | None = None,
        client_factory: Callable[[HandEndpoints], Any] = _default_client_factory,
    ) -> None:
        self.side = side
        self.endpoints = endpoints or HandEndpoints.for_node(default_node(side))
        self.settings = settings or HandSettings()
        self._client_factory = client_factory
        self._client: Any = None
        self._observed_rad: tuple[float, ...] | None = None
        self._sdk_errors = _sdk_error_types()

    def __enter__(self) -> HandLink:
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def open(self) -> None:
        """Connect, check the side, turn streaming on, and wait for a measured pose.

        Raise :class:`HandError` on failure; the hand is then left with streaming off.
        """
        if self._client is not None:
            raise RuntimeError("HandLink is already open")
        self._observed_rad = None
        with self._sdk("connect"):
            self._client = self._client_factory(self.endpoints)
        streaming_connected_at = time.monotonic() + self.settings.stream_connect_s
        try:
            with self._sdk("start"):
                self._wait_for_heartbeat()
                self._check_handedness()
                self._client.set_streaming_mode(True)
                if not self._client.wait_for_streaming_ready(timeout=self.settings.connect_timeout_s):
                    raise HandError(f"{self.side.value} hand did not enter streaming mode")
                time.sleep(max(0.0, streaming_connected_at - time.monotonic()))
                self._wait_for_observed_pose()
        except BaseException:
            client, self._client = self._client, None
            try:
                client.set_streaming_mode(False)
            except Exception as error:
                log.debug("%s hand: streaming off after a failed open: %s", self.side.value, error)
            client.close()
            raise

    def close(self) -> None:
        """Turn streaming off and disconnect. Safe to call more than once."""
        client = self._client
        if client is None:
            return
        self._client = None
        try:
            client.set_streaming_mode(False)
        except Exception as error:
            log.warning("%s hand: could not turn streaming off: %s", self.side.value, error)
        finally:
            client.close()

    def send(self, angles_rad: Sequence[float]) -> None:
        """Send 20 finger joint targets in radians, SDK order."""
        if len(angles_rad) != JOINT_COUNT:
            raise ValueError(f"expected {JOINT_COUNT} angles, got {len(angles_rad)}")
        if not all(math.isfinite(a) for a in angles_rad):
            raise ValueError(f"angles must be finite: {list(angles_rad)}")
        client = self._require_open()
        with self._sdk("send"):
            client.send_hand_streams(list(angles_rad), self.settings.torque, self.settings.velocity_saturation)

    def observed_rad(self) -> tuple[float, ...] | None:
        """Return the newest valid measured finger angles, or ``None`` if none arrived yet."""
        self._drain()
        return self._observed_rad

    def check(self) -> None:
        """Raise :class:`HandError` if the driver is silent, the hand is in thermal lockdown,
        or the hand left streaming mode (a fault, sleep, or another client)."""
        client = self._require_open()
        with self._sdk("status"):
            silent_ms = client.ms_since_last_heartbeat()
            if silent_ms > self.settings.heartbeat_timeout_s * 1000.0:
                raise HandError(f"{self.side.value} hand driver is silent ({silent_ms} ms)")
            if client.system_status().thermal_lockdown:
                raise HandError(f"{self.side.value} hand is in thermal lockdown")
            if not client.is_running_state():
                raise HandError(f"{self.side.value} hand left streaming mode (fault, sleep or another client)")
        self._drain()

    @contextmanager
    def _sdk(self, action: str) -> Iterator[None]:
        try:
            yield
        except self._sdk_errors as error:
            raise HandError(f"{self.side.value} hand: {action} failed: {error}") from error

    def _require_open(self) -> Any:
        if self._client is None:
            raise HandError(f"{self.side.value} hand is not open")
        return self._client

    def _wait_for_heartbeat(self) -> None:
        deadline = time.monotonic() + self.settings.connect_timeout_s
        while self._client.ms_since_last_heartbeat() > self.settings.heartbeat_timeout_s * 1000.0:
            if time.monotonic() > deadline:
                node = self.endpoints.command
                raise HandError(
                    f"no status from the {self.side.value} hand driver at {node} within "
                    f"{self.settings.connect_timeout_s:.0f} s. Is prohand-headless-ipc-host running?"
                )
            time.sleep(0.05)

    def _check_handedness(self) -> None:
        deadline = time.monotonic() + self.settings.connect_timeout_s
        while (code := self._client.system_status().handedness) == _HANDEDNESS_UNKNOWN:
            if time.monotonic() > deadline:
                raise HandError(f"the hand on the {self.side.value} driver did not report its side")
            time.sleep(0.05)
        if code != _HANDEDNESS_CODE[self.side]:
            raise HandError(
                f"the hand on the {self.side.value} driver is not a {self.side.value} hand. "
                "Check which hand each driver serves (--serial and --node)."
            )

    def _wait_for_observed_pose(self) -> None:
        deadline = time.monotonic() + self.settings.connect_timeout_s
        while True:
            self._drain()
            if self._observed_rad is not None:
                return
            if time.monotonic() > deadline:
                raise HandError(
                    f"the {self.side.value} hand reports no valid measured finger pose. "
                    "Update the hand firmware and the Proception Hand SDK."
                )
            time.sleep(0.02)

    def _drain(self) -> None:
        client = self._require_open()
        with self._sdk("status"):
            while (message := client.try_recv_message()) is not None:
                if type(message).__name__ == _OBSERVED_FRAME_CLASS and all(message.valid[: len(FINGERS)]):
                    self._observed_rad = tuple(float(p) for p in message.positions_rad)


def _sdk_error_types() -> tuple[type[Exception], ...]:
    try:
        from prohand_sdk import ProHandError  # pyright: ignore[reportMissingImports]
    except (ImportError, OSError):
        return ()
    return (ProHandError,)
