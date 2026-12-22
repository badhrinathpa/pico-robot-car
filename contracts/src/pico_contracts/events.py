"""Robot events streamed from the body to the brain (DESIGN §3)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import AwareDatetime, Field

from pico_contracts._base import VersionedModel


class EventType(StrEnum):
    """Kinds of robot event."""

    ROBOT_READY = "robot_ready"
    FACE_DETECTED = "face_detected"  # data = identity.FaceSeen fields
    FACE_LOST = "face_lost"  # data = identity.FaceLost fields
    ESTOP = "estop"
    RESUMED = "resumed"
    BATTERY_LOW = "battery_low"
    SHUTDOWN_PENDING = "shutdown_pending"
    OBSTACLE = "obstacle"
    FAULT = "fault"


EventValue = str | int | float | bool | None


class RobotEvent(VersionedModel):
    """One event with a flat key/value payload."""

    ts: AwareDatetime
    type: EventType
    data: dict[str, EventValue] = Field(default_factory=dict, max_length=32)
