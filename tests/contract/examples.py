"""One valid example per contract shape (keyed by name) for round-trip tests."""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import UUID, uuid4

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

NOW = dt.datetime(2027, 1, 4, 12, 0, tzinfo=dt.UTC)
LATER = NOW + dt.timedelta(seconds=30)
ID = UUID("00000000-0000-4000-8000-000000000001")


def status(**overrides: Any) -> sensors.RobotStatus:
    fields: dict[str, Any] = {
        "ts": NOW,
        "safety_state": sensors.SafetyState.READY,
        "estop_reason": None,
        "battery_v": 7.8,
        "battery_pct": 80,
        "distance_cm": 120.0,
        "grayscale": (900, 910, 905),
        "pan_deg": 0.0,
        "tilt_deg": 10.0,
        "steer_deg": 0.0,
        "camera_ok": True,
        "cpu_temp_c": 48.5,
        "lease_active": False,
        "uptime_s": 360,
    }
    return sensors.RobotStatus(**(fields | overrides))


def person() -> identity.PersonSummary:
    return identity.PersonSummary(
        person_id=ID,
        name="Sam",
        role=identity.PersonRole.GUEST,
        first_seen=NOW,
        last_seen=NOW,
        times_seen=2,
    )


def known_face(**overrides: Any) -> identity.FaceSeen:
    fields: dict[str, Any] = {
        "ts": NOW,
        "track_id": 7,
        "match": identity.FaceMatch.KNOWN,
        "quality_ok": True,
        "person_id": ID,
        "name": "Sam",
        "role": identity.PersonRole.GUEST,
        "times_seen": 2,
        "last_seen": NOW,
        "bbox_area": 0.12,
    }
    return identity.FaceSeen(**(fields | overrides))


def target() -> find.TargetDescriptor:
    return find.TargetDescriptor(name="mug", attributes=["red"], floor_level_plausible=True)


def examples() -> dict[str, Any]:
    """Return a valid instance for every name in the registry."""
    utterance = voice.Utterance(
        id=ID, ts=NOW, text="find my red mug", stt_confidence=0.9, in_follow_up=True
    )
    speak = voice.SpeakRequest(id=ID, text="Hi Sam!", follow_up_s=20, expect="short")
    return {
        "MotionCommand": motion.MotionCommand(
            id=ID, kind=motion.MotionKind.DRIVE, speed=30, duration_ms=1500, lease_id=uuid4()
        ),
        "MotionResult": motion.MotionResult(
            command_id=ID,
            outcome=motion.MotionOutcome.CLAMPED,
            reason="speed_capped",
            executed_ms=1500,
            applied_speed=20,
            applied_steer_deg=0.0,
        ),
        "RobotStatus": status(),
        "RobotEvent": events.RobotEvent(
            ts=NOW, type=events.EventType.OBSTACLE, data={"distance_cm": 18.0}
        ),
        "Utterance": utterance,
        "SpeakRequest": speak,
        "SpeakDone": voice.SpeakDone(id=ID, interrupted=False),
        "Frame": vision.Frame(
            id=ID,
            ts=NOW,
            jpeg_b64="/9j/4AAQ",
            pan_deg=30.0,
            tilt_deg=-10.0,
            faces_blurred=True,
            purpose="find_scan",
        ),
        "Detection": vision.Detection(
            frame_id=ID,
            present=True,
            confidence=0.71,
            bbox=(0.5, 0.6, 0.7, 0.9),
            location_hint="on the floor beside the couch",
        ),
        "SceneVerdict": vision.SceneVerdict(detections=[]),
        "TargetDescriptor": target(),
        "SearchAction": find.SearchAction(
            action=find.SearchActionType.TURN_LEFT, turn_deg=90, rationale="unexplored side"
        ),
        "FindOutcome": find.FindOutcome(
            session_id=ID,
            target=target(),
            phase=find.FindPhase.FOUND,
            reason="verified 3/3",
            location_hint="beside the couch",
            photo_frame_id=ID,
            moves_used=4,
            elapsed_s=72.5,
        ),
        "Headline": brief.Headline(
            title="Robots learn to fold laundry",
            source="IEEE Spectrum",
            url="https://spectrum.ieee.org/x",
            published=NOW,
        ),
        "WeatherSummary": brief.WeatherSummary(
            temp_c=-4.0, high_c=-1.0, low_c=-9.0, condition="light snow", precip_pct=60
        ),
        "BriefContext": brief.BriefContext(
            date=NOW.date(),
            health=status(),
            headlines=[],
            weather=None,
            last_sessions=[memory.LogEntry(id=1, ts=NOW, text="calibrated servos")],
            next_steps=["write the find controller"],
            missing=[brief.Section.WEATHER],
        ),
        "BriefScript": brief.BriefScript(
            text="Good morning!", word_count=2, sections_covered=[brief.Section.HEALTH]
        ),
        "LogEntry": memory.LogEntry(ts=NOW, text="tested Ollama vision", tags=["vision"]),
        "EgressGrant": egress.EgressGrant(
            session_id=ID,
            skill="find_object",
            purposes=frozenset({"find_scan", "find_verify"}),
            issued_at=NOW,
            expires_at=LATER,
        ),
        "ConfirmGrant": egress.ConfirmGrant(
            session_id=ID, skill="find_object", utterance_id=ID, issued_at=NOW, expires_at=LATER
        ),
        "FaceSeen": known_face(),
        "FaceLost": identity.FaceLost(ts=NOW, track_id=7, seen_s=42.0),
        "PersonSummary": person(),
        "EnrollResult": identity.EnrollResult(
            outcome=identity.EnrollOutcome.ENROLLED, person=person()
        ),
        "ConsentGrant": identity.ConsentGrant(
            session_id=ID,
            track_id=7,
            name="Sam",
            utterance_id=ID,
            issued_at=NOW,
            expires_at=LATER,
        ),
        "ForgetGrant": identity.ForgetGrant(
            session_id=ID, person_id=ID, utterance_id=ID, issued_at=NOW, expires_at=LATER
        ),
        "NameCapture": identity.NameCapture(name="Sam"),
        "HelloReply": safety_rpc.HelloReply(
            ok=True, daemon_version="1.0", state=sensors.SafetyState.LOCKED
        ),
        "StateReply": safety_rpc.StateReply(state=sensors.SafetyState.READY),
        "LeaseReply": safety_rpc.LeaseReply(ok=True, expires_at=LATER),
        "OkReply": safety_rpc.OkReply(ok=True, state=sensors.SafetyState.READY),
        "ErrorReply": safety_rpc.ErrorReply(reason="unparseable_request"),
        "VoiceMessage": voice.UtteranceMsg(payload=utterance),
        "SafetyRequest": safety_rpc.LeaseRequest(op="lease_renew", lease_id=ID),
    }
