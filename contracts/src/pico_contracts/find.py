"""Fetch & Find skill models (DESIGN §3, §8.5)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from pico_contracts._base import PicoModel, VersionedModel

Attribute = Annotated[str, Field(min_length=1, max_length=30)]


class TargetDescriptor(PicoModel):
    """target_parser output: what to look for."""

    name: str = Field(min_length=1, max_length=40)  # "mug"
    attributes: list[Attribute] = Field(default_factory=list, max_length=5)  # ["red"]
    floor_level_plausible: bool


class SearchActionType(StrEnum):
    """The only actions search_strategist may propose."""

    RESCAN_TILT_UP = "rescan_tilt_up"
    RESCAN_TILT_DOWN = "rescan_tilt_down"
    ADVANCE = "advance"
    REVERSE = "reverse"
    TURN_LEFT = "turn_left"
    TURN_RIGHT = "turn_right"
    GIVE_UP = "give_up"


DISTANCE_ACTIONS = frozenset({SearchActionType.ADVANCE, SearchActionType.REVERSE})
TURN_ACTIONS = frozenset({SearchActionType.TURN_LEFT, SearchActionType.TURN_RIGHT})


class SearchAction(PicoModel):
    """search_strategist output. Shape is checked here; MotionGuard checks safety."""

    action: SearchActionType
    distance_cm: int | None = Field(None, ge=5, le=60)
    turn_deg: Literal[45, 90] | None = None
    rationale: str = Field(max_length=200)

    @model_validator(mode="after")
    def _params_match_action(self) -> Self:
        needs_distance = self.action in DISTANCE_ACTIONS
        needs_turn = self.action in TURN_ACTIONS
        if needs_distance != (self.distance_cm is not None):
            raise ValueError(
                f"distance_cm must be set exactly for advance/reverse, not {self.action}"
            )
        if needs_turn != (self.turn_deg is not None):
            raise ValueError(f"turn_deg must be set exactly for turns, not {self.action}")
        return self


class FindPhase(StrEnum):
    """States of the FindController state machine."""

    IDLE = "idle"
    PARSE = "parse"
    CONFIRM = "confirm"
    SCAN = "scan"
    DECIDE = "decide"
    MOVE = "move"
    APPROACH = "approach"
    VERIFY = "verify"
    FOUND = "found"
    NOT_FOUND = "not_found"
    ABORTED = "aborted"


class FindOutcome(VersionedModel):
    """Final result of one find session."""

    session_id: UUID
    target: TargetDescriptor
    phase: Literal[FindPhase.FOUND, FindPhase.NOT_FOUND, FindPhase.ABORTED]
    reason: str = Field(max_length=120)
    location_hint: str | None = Field(max_length=120)
    photo_frame_id: UUID | None
    moves_used: int = Field(ge=0, le=100)
    elapsed_s: float = Field(ge=0)

    @model_validator(mode="after")
    def _found_has_location(self) -> Self:
        if self.phase is FindPhase.FOUND and self.location_hint is None:
            raise ValueError("found outcome needs a location_hint")
        return self
