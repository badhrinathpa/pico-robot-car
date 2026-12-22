"""Session-scoped permission grants for cloud egress and driving (DESIGN §3, §9)."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field

from pico_contracts._base import TimeWindow

EgressPurpose = Literal["find_scan", "find_verify"]


class EgressGrant(TimeWindow):
    """Lets find frames go to a cloud vision model. Lifetime = find budget + 30 s."""

    session_id: UUID
    skill: Literal["find_object"]
    purposes: frozenset[EgressPurpose] = Field(min_length=1)


class ConfirmGrant(TimeWindow):
    """Proof that the user said "yes" to driving, captured by the pre-router."""

    session_id: UUID
    skill: str = Field(min_length=1, max_length=40)
    utterance_id: UUID
