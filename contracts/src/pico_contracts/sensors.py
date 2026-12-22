"""Safety state and robot telemetry (DESIGN §3, §5.2)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Self

from pydantic import AwareDatetime, Field, model_validator

from pico_contracts._base import VersionedModel

GrayscaleReading = Annotated[int, Field(ge=0, le=4095)]  # Robot HAT 12-bit ADC


class SafetyState(StrEnum):
    """States of the safety daemon's state machine."""

    BOOT = "boot"
    LOCKED = "locked"
    READY = "ready"
    MOVING = "moving"
    ESTOP = "estop"
    SHUTTING_DOWN = "shutting_down"


class RobotStatus(VersionedModel):
    """Telemetry snapshot published at 10 Hz."""

    ts: AwareDatetime
    safety_state: SafetyState
    estop_reason: str | None = Field(max_length=80)
    battery_v: float = Field(ge=0, le=20)
    battery_pct: int = Field(ge=0, le=100)
    distance_cm: float | None = Field(ge=0, le=500)  # None = sensor fault
    grayscale: tuple[GrayscaleReading, GrayscaleReading, GrayscaleReading] | None
    pan_deg: float = Field(ge=-90, le=90)
    tilt_deg: float = Field(ge=-45, le=70)
    steer_deg: float = Field(ge=-45, le=45)
    camera_ok: bool
    cpu_temp_c: float = Field(ge=-40, le=125)
    lease_active: bool
    uptime_s: int = Field(ge=0)

    @model_validator(mode="after")
    def _estop_has_reason(self) -> Self:
        in_estop = self.safety_state is SafetyState.ESTOP
        if in_estop != (self.estop_reason is not None):
            raise ValueError("estop_reason must be set exactly when safety_state is estop")
        return self
