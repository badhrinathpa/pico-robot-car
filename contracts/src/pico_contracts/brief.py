"""Morning-brief models (DESIGN §3, §8.4)."""

from __future__ import annotations

import datetime as dt
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, Field

from pico_contracts._base import PicoModel
from pico_contracts.memory import LogEntry
from pico_contracts.sensors import RobotStatus

NextStep = Annotated[str, Field(min_length=1, max_length=200)]


class Section(StrEnum):
    """Sections of the morning brief."""

    HEALTH = "health"
    NEWS = "news"
    WEATHER = "weather"
    PROJECT = "project"


class Headline(PicoModel):
    """One news headline from info-mcp."""

    title: str = Field(min_length=1, max_length=300)
    source: str = Field(max_length=80)
    url: str = Field(max_length=2000, pattern=r"^https?://")
    published: AwareDatetime | None


class WeatherSummary(PicoModel):
    """Today's weather from Open-Meteo."""

    temp_c: float = Field(ge=-60, le=60)
    high_c: float = Field(ge=-60, le=60)
    low_c: float = Field(ge=-60, le=60)
    condition: str = Field(max_length=60)
    precip_pct: int = Field(ge=0, le=100)


class BriefContext(PicoModel):
    """Everything context_gather collected; missing sections are listed, not invented."""

    date: dt.date
    health: RobotStatus | None
    headlines: list[Headline] = Field(max_length=10)
    weather: WeatherSummary | None
    last_sessions: list[LogEntry] = Field(max_length=5)
    next_steps: list[NextStep] = Field(max_length=10)
    missing: list[Section] = Field(default_factory=list, max_length=4)


class BriefScript(PicoModel):
    """brief_writer output. ScriptValidator enforces plain text and ≤ 230 words."""

    text: str = Field(min_length=1, max_length=1800)
    word_count: int = Field(ge=0)
    sections_covered: list[Section] = Field(max_length=4)
