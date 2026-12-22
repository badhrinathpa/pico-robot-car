"""Greeter identity models (DESIGN §3, §6.5, §8.8).

No model in this module, or anywhere in the contracts, has an embedding field: face
embeddings never leave the Pi. ``tests/contract/test_no_embeddings.py`` enforces it.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, Field, model_validator

from pico_contracts._base import PicoModel, TimeWindow, VersionedModel
from pico_contracts.events import EventType, RobotEvent

MAX_NAME_CHARS = 30
MAX_NAME_TOKENS = 3
_NAME_TOKEN = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'-]{0,19}$")
NAME_STOP_WORDS = frozenset(
    {
        "bye", "hello", "hey", "hi", "i", "im", "is", "it", "its", "maybe", "my", "name",
        "no", "nobody", "none", "nope", "nothing", "ok", "okay", "pico", "robot", "stop",
        "sure", "the", "uh", "um", "what", "yeah", "yes",
    }
)  # fmt: skip


def normalise_person_name(raw: str) -> str:
    """Validate a spoken person name and return it ready for speech.

    Rules: 1-3 letter tokens (apostrophes and hyphens allowed inside), ≤ 30 characters,
    no stop-word token. All-lower or all-upper names are title-cased; mixed case
    ("McDonald") is kept.

    Raises:
        ValueError: if the name breaks any rule.
    """
    name = _speech_case(" ".join(raw.split()))
    tokens = name.split()
    _check_shape(name, tokens)
    _check_tokens(tokens)
    return name


def _check_shape(name: str, tokens: list[str]) -> None:
    if not 1 <= len(tokens) <= MAX_NAME_TOKENS or len(name) > MAX_NAME_CHARS:
        raise ValueError("a name has 1-3 words and at most 30 characters")


def _check_tokens(tokens: list[str]) -> None:
    if not all(_NAME_TOKEN.match(token) for token in tokens):
        raise ValueError("a name may only contain letters, apostrophes and hyphens")
    if any(token.lower() in NAME_STOP_WORDS for token in tokens):
        raise ValueError("not a name")


def _speech_case(name: str) -> str:
    # Validation runs on the re-cased result: str.title() can leave the allowed letter set.
    return name.title() if name.islower() or name.isupper() else name


PersonName = Annotated[str, AfterValidator(normalise_person_name)]


class FaceMatch(StrEnum):
    """Result band of matching a face against the gallery."""

    KNOWN = "known"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"


class PersonRole(StrEnum):
    """Role of a gallery person. Owner is set only from the dashboard."""

    OWNER = "owner"
    GUEST = "guest"


class FaceSeen(VersionedModel):
    """A new stable primary face (body -> brain, payload of ``face_detected``)."""

    ts: AwareDatetime
    track_id: int = Field(ge=0)
    match: FaceMatch
    quality_ok: bool  # False: no crop passed the quality gate within 3 s
    person_id: UUID | None = None
    name: PersonName | None = None
    role: PersonRole | None = None
    times_seen: int = Field(0, ge=0)
    last_seen: AwareDatetime | None = None
    bbox_area: float = Field(ge=0, le=1)  # fraction of the frame
    other_faces: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _identity_only_when_known(self) -> Self:
        if not self.quality_ok and self.match is not FaceMatch.UNKNOWN:
            raise ValueError("without a quality crop the match must be unknown")
        if self.match is FaceMatch.KNOWN:
            self._require_identity()
        else:
            self._forbid_identity()
        return self

    def _require_identity(self) -> None:
        if None in (self.person_id, self.name, self.role):
            raise ValueError("a known face needs person_id, name and role")

    def _forbid_identity(self) -> None:
        carried = (self.person_id, self.name, self.role, self.last_seen)
        if carried != (None, None, None, None) or self.times_seen:
            raise ValueError("only a known face may carry identity")

    def to_event(self) -> RobotEvent:
        """Wrap this face in a ``face_detected`` event (flat JSON-safe data)."""
        data = self.model_dump(mode="json", exclude={"v", "ts"})
        return RobotEvent(ts=self.ts, type=EventType.FACE_DETECTED, data=data)

    @classmethod
    def from_event(cls, event: RobotEvent) -> FaceSeen:
        """Parse the payload of a ``face_detected`` event."""
        if event.type is not EventType.FACE_DETECTED:
            raise ValueError(f"expected face_detected, got {event.type}")
        return cls.model_validate({**event.data, "ts": event.ts, "v": event.v})


class FaceLost(VersionedModel):
    """A tracked face disappeared for 3 s (payload of ``face_lost``)."""

    ts: AwareDatetime
    track_id: int = Field(ge=0)
    seen_s: float = Field(ge=0)

    def to_event(self) -> RobotEvent:
        """Wrap in a ``face_lost`` event."""
        data = self.model_dump(mode="json", exclude={"v", "ts"})
        return RobotEvent(ts=self.ts, type=EventType.FACE_LOST, data=data)

    @classmethod
    def from_event(cls, event: RobotEvent) -> FaceLost:
        """Parse the payload of a ``face_lost`` event."""
        if event.type is not EventType.FACE_LOST:
            raise ValueError(f"expected face_lost, got {event.type}")
        return cls.model_validate({**event.data, "ts": event.ts, "v": event.v})


class PersonSummary(PicoModel):
    """The only identity shape that leaves the Pi."""

    person_id: UUID
    name: PersonName
    role: PersonRole
    first_seen: AwareDatetime
    last_seen: AwareDatetime
    times_seen: int = Field(ge=0)


class EnrollOutcome(StrEnum):
    """Result of ``enroll_face`` / ``confirm_identity``."""

    ENROLLED = "enrolled"
    MERGED = "merged"
    NOT_MATCHED = "not_matched"
    TRACK_LOST = "track_lost"
    LOW_QUALITY = "low_quality"
    GALLERY_FULL = "gallery_full"
    DISABLED = "disabled"
    DENIED = "denied"


_WITH_PERSON = frozenset({EnrollOutcome.ENROLLED, EnrollOutcome.MERGED})


class EnrollResult(VersionedModel):
    """Body's answer to an identity tool call."""

    outcome: EnrollOutcome
    person: PersonSummary | None = None

    @model_validator(mode="after")
    def _person_iff_success(self) -> Self:
        if (self.outcome in _WITH_PERSON) != (self.person is not None):
            raise ValueError("person must be set exactly for enrolled/merged")
        return self


class ConsentGrant(TimeWindow):
    """Proof that the person in ``track_id`` said yes to being remembered as ``name``."""

    session_id: UUID
    track_id: int = Field(ge=0)
    name: PersonName
    utterance_id: UUID


class ForgetGrant(TimeWindow):
    """Proof that the user confirmed "forget me" for ``person_id``."""

    session_id: UUID
    person_id: UUID
    utterance_id: UUID


class NameCapture(PicoModel):
    """name_extractor output. Deliberately loose: re-validated with ``normalise_person_name``."""

    name: str | None = Field(None, max_length=MAX_NAME_CHARS)
