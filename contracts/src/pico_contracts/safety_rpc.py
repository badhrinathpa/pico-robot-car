"""JSON-lines protocol on the safety daemon's Unix socket (DESIGN §5.4).

Requests are a discriminated union on ``op``. Every reply is one of the reply models or
``ErrorReply``; a request that fails to parse gets ``ErrorReply`` (fail closed).
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, TypeAdapter

from pico_contracts._base import PicoModel, Version
from pico_contracts.motion import MotionCommand
from pico_contracts.sensors import SafetyState

Reason = Annotated[str, Field(min_length=1, max_length=80)]


class HelloRequest(PicoModel):
    """First message from the body; the daemon checks the contract major version."""

    op: Literal["hello"] = "hello"
    version: Version
    client: Literal["body"] = "body"


class HeartbeatRequest(PicoModel):
    """Body heartbeat, every 250 ms."""

    op: Literal["heartbeat"] = "heartbeat"


class MotionRequest(PicoModel):
    """Execute one motion command; the reply is a ``MotionResult``."""

    op: Literal["motion"] = "motion"
    command: MotionCommand


class LeaseRequest(PicoModel):
    """Open, renew or close a motion lease."""

    op: Literal["lease_open", "lease_renew", "lease_close"]
    lease_id: UUID


class StatusRequest(PicoModel):
    """Ask for one ``RobotStatus``."""

    op: Literal["status"] = "status"


class EstopRequest(PicoModel):
    """Latch an E-STOP."""

    op: Literal["estop"] = "estop"
    reason: Reason


class ResumeRequest(PicoModel):
    """Clear an E-STOP. Only humans hold the token; the brain never does."""

    op: Literal["resume"] = "resume"
    human_token: str = Field(min_length=16, max_length=256, repr=False)


class PrepareShutdownRequest(PicoModel):
    """Lock motors, centre servos, then power off after 5 s."""

    op: Literal["prepare_shutdown"] = "prepare_shutdown"
    reason: Reason


class SubscribeRequest(PicoModel):
    """Stream ``RobotStatus`` (10 Hz) and ``RobotEvent`` on this connection."""

    op: Literal["subscribe"] = "subscribe"


SafetyRequest = Annotated[
    HelloRequest
    | HeartbeatRequest
    | MotionRequest
    | LeaseRequest
    | StatusRequest
    | EstopRequest
    | ResumeRequest
    | PrepareShutdownRequest
    | SubscribeRequest,
    Field(discriminator="op"),
]
SAFETY_REQUEST: TypeAdapter[SafetyRequest] = TypeAdapter(SafetyRequest)


class HelloReply(PicoModel):
    """Answer to ``hello``. ``ok`` is False on a major-version mismatch."""

    ok: bool
    daemon_version: Version
    state: SafetyState


class StateReply(PicoModel):
    """Answer to ``heartbeat`` and ``estop``."""

    state: SafetyState


class LeaseReply(PicoModel):
    """Answer to a lease request."""

    ok: bool
    expires_at: AwareDatetime | None = None
    reason: Reason | None = None


class OkReply(PicoModel):
    """Answer to ``resume`` and ``prepare_shutdown``."""

    ok: bool
    state: SafetyState


class ErrorReply(PicoModel):
    """Any request the daemon could not parse or refuses outright."""

    ok: Literal[False] = False
    reason: Reason
