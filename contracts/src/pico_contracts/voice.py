"""Voice gateway <-> brain messages (DESIGN §3, §7.3)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, TypeAdapter

from pico_contracts._base import PicoModel, Probability, VersionedModel


class Utterance(VersionedModel):
    """A transcribed user utterance (voice gateway -> brain). Audio never leaves the Air."""

    id: UUID
    ts: AwareDatetime
    text: str = Field(min_length=1, max_length=1000)
    stt_confidence: Probability
    in_follow_up: bool  # captured in the follow-up window (no wake word)


class SpeakRequest(VersionedModel):
    """Text for the voice gateway to speak (brain -> voice gateway)."""

    id: UUID
    text: str = Field(min_length=1, max_length=2000)  # plain text, validated upstream
    interruptible: bool = True
    open_follow_up: bool = True
    follow_up_s: int = Field(10, ge=0, le=30)  # greeter conversation mode uses 20
    expect: Literal["any", "short"] = "any"  # "short": accept 1-word replies (name, yes/no)


class SpeakDone(VersionedModel):
    """Voice gateway finished (or was interrupted while) speaking a request."""

    id: UUID
    interrupted: bool


class VoiceState(StrEnum):
    """Turn-taking states of the voice gateway (DESIGN §7.2)."""

    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    WAITING = "WAITING"
    SPEAKING = "SPEAKING"
    FOLLOW_UP = "FOLLOW_UP"


class VoiceStatePayload(PicoModel):
    """Payload of a `state` message."""

    state: VoiceState


class UtteranceMsg(PicoModel):
    """WebSocket envelope: utterance."""

    type: Literal["utterance"] = "utterance"
    payload: Utterance


class SpeakMsg(PicoModel):
    """WebSocket envelope: speak."""

    type: Literal["speak"] = "speak"
    payload: SpeakRequest


class SpeakDoneMsg(PicoModel):
    """WebSocket envelope: speak_done."""

    type: Literal["speak_done"] = "speak_done"
    payload: SpeakDone


class StateMsg(PicoModel):
    """WebSocket envelope: voice gateway state change."""

    type: Literal["state"] = "state"
    payload: VoiceStatePayload


class PingMsg(PicoModel):
    """WebSocket keep-alive request."""

    type: Literal["ping"] = "ping"


class PongMsg(PicoModel):
    """WebSocket keep-alive reply."""

    type: Literal["pong"] = "pong"


VoiceMessage = Annotated[
    UtteranceMsg | SpeakMsg | SpeakDoneMsg | StateMsg | PingMsg | PongMsg,
    Field(discriminator="type"),
]
VOICE_MESSAGE: TypeAdapter[VoiceMessage] = TypeAdapter(VoiceMessage)
