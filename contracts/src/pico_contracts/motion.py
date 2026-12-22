"""Motion commands sent to the safety daemon and their results (DESIGN §3, §5)."""

from __future__ import annotations

from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import Field, model_validator

from pico_contracts._base import VersionedModel


class MotionKind(StrEnum):
    """What a motion command moves."""

    DRIVE = "drive"  # straight, signed speed
    ARC = "arc"  # drive with steering angle
    STEER = "steer"  # steering servo only (wiggle)
    PAN_TILT = "pan_tilt"  # camera servos only
    STOP = "stop"


WHEEL_KINDS = frozenset({MotionKind.DRIVE, MotionKind.ARC})


class MotionCommand(VersionedModel):
    """One time-bounded actuator command. Caps are applied again by the daemon."""

    id: UUID
    kind: MotionKind
    speed: int = Field(0, ge=-100, le=100)
    steer_deg: float = Field(0, ge=-45, le=45)
    pan_deg: float | None = Field(None, ge=-90, le=90)
    tilt_deg: float | None = Field(None, ge=-45, le=70)
    duration_ms: int = Field(0, ge=0, le=5000)
    lease_id: UUID | None = None

    @model_validator(mode="after")
    def _fields_match_kind(self) -> Self:
        if self.kind in WHEEL_KINDS:
            self._check_wheel_motion()
        elif self.kind is MotionKind.PAN_TILT and self.pan_deg is None and self.tilt_deg is None:
            raise ValueError("pan_tilt needs pan_deg or tilt_deg")
        return self

    def _check_wheel_motion(self) -> None:
        if self.lease_id is None:
            raise ValueError("drive/arc need a lease_id")
        if self.duration_ms == 0:
            raise ValueError("drive/arc need a duration_ms > 0")


class MotionOutcome(StrEnum):
    """How the daemon handled a motion command."""

    COMPLETED = "completed"
    CLAMPED = "clamped"
    REFUSED = "refused"
    INTERRUPTED = "interrupted"


class MotionResult(VersionedModel):
    """Daemon's answer to a motion command, sent when it finishes or is refused."""

    command_id: UUID
    outcome: MotionOutcome
    reason: str | None = Field(None, max_length=80)  # e.g. "obstacle_18cm", "lease_expired"
    executed_ms: int = Field(ge=0, le=5000)
    applied_speed: int = Field(ge=-100, le=100)
    applied_steer_deg: float = Field(ge=-45, le=45)

    @model_validator(mode="after")
    def _reason_when_not_completed(self) -> Self:
        if self.outcome is not MotionOutcome.COMPLETED and not self.reason:
            raise ValueError(f"{self.outcome} needs a reason")
        return self
