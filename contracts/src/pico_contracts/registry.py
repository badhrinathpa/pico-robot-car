"""Every wire shape in the contracts, for snapshots and round-trip tests."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, TypeAdapter

from pico_contracts import (
    brief,
    egress,
    events,
    find,
    identity,
    memory,
    motion,
    safety_rpc,
    sensors,
    vision,
    voice,
)

MODELS: tuple[type[BaseModel], ...] = (
    motion.MotionCommand,
    motion.MotionResult,
    sensors.RobotStatus,
    events.RobotEvent,
    voice.Utterance,
    voice.SpeakRequest,
    voice.SpeakDone,
    vision.Frame,
    vision.Detection,
    vision.SceneVerdict,
    find.TargetDescriptor,
    find.SearchAction,
    find.FindOutcome,
    brief.Headline,
    brief.WeatherSummary,
    brief.BriefContext,
    brief.BriefScript,
    memory.LogEntry,
    egress.EgressGrant,
    egress.ConfirmGrant,
    identity.FaceSeen,
    identity.FaceLost,
    identity.PersonSummary,
    identity.EnrollResult,
    identity.ConsentGrant,
    identity.ForgetGrant,
    identity.NameCapture,
    safety_rpc.HelloReply,
    safety_rpc.StateReply,
    safety_rpc.LeaseReply,
    safety_rpc.OkReply,
    safety_rpc.ErrorReply,
)

UNIONS: dict[str, TypeAdapter[Any]] = {
    "VoiceMessage": voice.VOICE_MESSAGE,
    "SafetyRequest": safety_rpc.SAFETY_REQUEST,
}


def json_schemas() -> dict[str, dict[str, Any]]:
    """Return the JSON schema of every wire shape, keyed by name."""
    schemas = {model.__name__: model.model_json_schema() for model in MODELS}
    schemas.update({name: adapter.json_schema() for name, adapter in UNIONS.items()})
    return schemas
