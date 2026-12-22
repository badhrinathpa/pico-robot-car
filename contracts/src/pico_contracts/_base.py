"""Base classes and shared field types for every contract model."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from pico_contracts.version import CONTRACT_VERSION, VERSION_PATTERN, is_compatible

Version = Annotated[str, Field(pattern=VERSION_PATTERN)]
Probability = Annotated[float, Field(ge=0, le=1)]
ShortText = Annotated[str, Field(max_length=120)]


class PicoModel(BaseModel):
    """Immutable, closed model: unknown fields and NaN/inf are rejected (fail closed)."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class VersionedModel(PicoModel):
    """Top-level wire message carrying the contract version `v`.

    A message from a peer with a different contract major version is rejected at parse
    time, so incompatible components can never act on each other's data.
    """

    v: Version = CONTRACT_VERSION

    @field_validator("v")
    @classmethod
    def _compatible_major(cls, value: str) -> str:
        if not is_compatible(value):
            raise ValueError(f"incompatible contract version {value!r}")
        return value


class TimeWindow(PicoModel):
    """Mixin for grants: a half-open validity window [issued_at, expires_at)."""

    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def _window_is_positive(self) -> Self:
        if self.expires_at <= self.issued_at:
            raise ValueError("expires_at must be after issued_at")
        return self

    def is_active(self, now: datetime) -> bool:
        """Return True iff `now` (timezone-aware) lies inside the validity window."""
        return self.issued_at <= now < self.expires_at
