"""Project-memory models (DESIGN §3, §11)."""

from __future__ import annotations

from typing import Annotated

from pydantic import AwareDatetime, Field

from pico_contracts._base import PicoModel

Tag = Annotated[str, Field(min_length=1, max_length=30)]


class LogEntry(PicoModel):
    """One logged project session."""

    id: int | None = Field(None, ge=1)
    ts: AwareDatetime
    text: str = Field(min_length=1, max_length=2000)
    tags: list[Tag] = Field(default_factory=list, max_length=10)
