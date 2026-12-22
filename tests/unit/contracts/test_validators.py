"""Boundary and decision-table tests for every deterministic rule in the contracts."""

from __future__ import annotations

import datetime as dt
from typing import Any
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pico_contracts import brief, events, find, identity, motion, sensors, version, vision, voice
from tests.contract.examples import ID, LATER, NOW, examples, known_face, status

# ----------------------------------------------------------------------------- version


@pytest.mark.parametrize(
    ("peer", "ok"),
    [("1.0", True), ("1.7", True), ("2.0", False), ("0.9", False), ("1", False), ("x.y", False)],
)
def test_version_compatibility(peer: str, ok: bool) -> None:
    assert version.is_compatible(peer) is ok


def test_major_rejects_malformed() -> None:
    with pytest.raises(ValueError, match="invalid contract version"):
        version.major("1.0.0")


def test_incompatible_message_version_is_rejected() -> None:
    payload = examples()["SpeakDone"].model_dump(mode="json") | {"v": "2.0"}
    with pytest.raises(ValidationError, match="incompatible contract version"):
        voice.SpeakDone.model_validate(payload)


def test_naive_timestamps_are_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        voice.Utterance(
            id=ID, ts=dt.datetime(2027, 1, 4), text="hi", stt_confidence=1, in_follow_up=False
        )


def test_nan_is_rejected() -> None:
    with pytest.raises(ValidationError):
        status(distance_cm=float("nan"))


# ----------------------------------------------------------------------------- motion


def _command(**overrides: Any) -> motion.MotionCommand:
    fields: dict[str, Any] = {"id": ID, "kind": motion.MotionKind.STEER, "steer_deg": 15}
    return motion.MotionCommand(**(fields | overrides))


@pytest.mark.parametrize("kind", [motion.MotionKind.DRIVE, motion.MotionKind.ARC])
def test_wheel_motion_needs_a_lease(kind: motion.MotionKind) -> None:
    with pytest.raises(ValidationError, match="lease_id"):
        _command(kind=kind, speed=20, duration_ms=500)


def test_wheel_motion_needs_a_duration() -> None:
    with pytest.raises(ValidationError, match="duration_ms"):
        _command(kind=motion.MotionKind.DRIVE, speed=20, lease_id=uuid4())


def test_pan_tilt_needs_an_angle() -> None:
    with pytest.raises(ValidationError, match="pan_deg or tilt_deg"):
        _command(kind=motion.MotionKind.PAN_TILT)


def test_steer_and_pan_tilt_need_no_lease() -> None:
    assert _command().lease_id is None
    assert _command(kind=motion.MotionKind.PAN_TILT, tilt_deg=10).tilt_deg == 10


@pytest.mark.parametrize(
    ("field", "value", "ok"),
    [
        ("speed", 100, True),
        ("speed", 101, False),
        ("speed", -101, False),
        ("steer_deg", 45, True),
        ("steer_deg", 45.01, False),
        ("duration_ms", 5000, True),
        ("duration_ms", 5001, False),
        ("tilt_deg", 70, True),
        ("tilt_deg", -45.5, False),
    ],
)
def test_motion_schema_bounds(field: str, value: float, ok: bool) -> None:
    fields: dict[str, Any] = {"kind": motion.MotionKind.ARC, "lease_id": uuid4(), "duration_ms": 1}
    if ok:
        assert getattr(_command(**(fields | {field: value})), field) == value
    else:
        with pytest.raises(ValidationError):
            _command(**(fields | {field: value}))


def test_non_completed_result_needs_reason() -> None:
    with pytest.raises(ValidationError, match="needs a reason"):
        motion.MotionResult(
            command_id=ID,
            outcome=motion.MotionOutcome.REFUSED,
            executed_ms=0,
            applied_speed=0,
            applied_steer_deg=0,
        )


# ----------------------------------------------------------------------------- sensors


def test_estop_requires_reason() -> None:
    with pytest.raises(ValidationError, match="estop_reason"):
        status(safety_state=sensors.SafetyState.ESTOP)


def test_reason_only_in_estop() -> None:
    with pytest.raises(ValidationError, match="estop_reason"):
        status(estop_reason="button")


def test_estop_with_reason_is_valid() -> None:
    assert status(safety_state=sensors.SafetyState.ESTOP, estop_reason="cliff").estop_reason


def test_grayscale_is_a_12_bit_reading() -> None:
    with pytest.raises(ValidationError):
        status(grayscale=(0, 4096, 10))


# ----------------------------------------------------------------------------- vision / find


@pytest.mark.parametrize("purpose", ["find_scan", "find_verify"])
def test_find_frames_must_be_blurred(purpose: str) -> None:
    with pytest.raises(ValidationError, match="blurred"):
        vision.Frame(
            id=ID,
            ts=NOW,
            jpeg_b64="abcd",
            pan_deg=0,
            tilt_deg=0,
            faces_blurred=False,
            purpose=purpose,  # type: ignore[arg-type]
        )


def test_dashboard_frames_may_be_unblurred() -> None:
    frame = vision.Frame(
        id=ID,
        ts=NOW,
        jpeg_b64="abcd",
        pan_deg=0,
        tilt_deg=0,
        faces_blurred=False,
        purpose="dashboard",
    )
    assert not frame.faces_blurred


@pytest.mark.parametrize("bbox", [(0.5, 0.1, 0.5, 0.9), (0.1, 0.9, 0.2, 0.8), (0, 0, 1.01, 1)])
def test_bad_bbox_is_rejected(bbox: tuple[float, float, float, float]) -> None:
    with pytest.raises(ValidationError):
        vision.Detection(frame_id=ID, present=True, confidence=0.5, bbox=bbox, location_hint="")


@pytest.mark.parametrize(
    ("action", "distance", "turn", "ok"),
    [
        (find.SearchActionType.ADVANCE, 5, None, True),
        (find.SearchActionType.ADVANCE, 60, None, True),
        (find.SearchActionType.ADVANCE, 4, None, False),
        (find.SearchActionType.ADVANCE, 61, None, False),
        (find.SearchActionType.ADVANCE, None, None, False),
        (find.SearchActionType.REVERSE, 20, 90, False),
        (find.SearchActionType.TURN_RIGHT, None, 45, True),
        (find.SearchActionType.TURN_RIGHT, None, None, False),
        (find.SearchActionType.TURN_LEFT, None, 30, False),
        (find.SearchActionType.GIVE_UP, None, None, True),
        (find.SearchActionType.GIVE_UP, 10, None, False),
        (find.SearchActionType.RESCAN_TILT_UP, None, 90, False),
    ],
)
def test_search_action_decision_table(
    action: find.SearchActionType, distance: int | None, turn: int | None, ok: bool
) -> None:
    def build() -> find.SearchAction:
        return find.SearchAction.model_validate(
            {"action": action, "distance_cm": distance, "turn_deg": turn, "rationale": "r"}
        )

    if ok:
        assert build().action is action
    else:
        with pytest.raises(ValidationError):
            build()


def test_found_outcome_needs_location() -> None:
    payload = examples()["FindOutcome"].model_dump() | {"location_hint": None}
    with pytest.raises(ValidationError, match="location_hint"):
        find.FindOutcome.model_validate(payload)


def test_target_has_at_most_five_attributes() -> None:
    with pytest.raises(ValidationError):
        find.TargetDescriptor(name="mug", attributes=["a"] * 6, floor_level_plausible=True)


def test_headline_url_must_be_http() -> None:
    with pytest.raises(ValidationError):
        brief.Headline(title="t", source="s", url="javascript:alert(1)", published=None)


# ----------------------------------------------------------------------------- voice


@pytest.mark.parametrize(("value", "ok"), [(0, True), (30, True), (31, False), (-1, False)])
def test_follow_up_bounds(value: int, ok: bool) -> None:
    if ok:
        assert voice.SpeakRequest(id=ID, text="hi", follow_up_s=value).follow_up_s == value
    else:
        with pytest.raises(ValidationError):
            voice.SpeakRequest(id=ID, text="hi", follow_up_s=value)


def test_empty_utterance_is_rejected() -> None:
    with pytest.raises(ValidationError):
        voice.Utterance(id=ID, ts=NOW, text="", stt_confidence=0.5, in_follow_up=False)


# ----------------------------------------------------------------------------- grants


def test_grant_window_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="expires_at"):
        identity.ForgetGrant(
            session_id=ID, person_id=ID, utterance_id=ID, issued_at=NOW, expires_at=NOW
        )


@pytest.mark.parametrize(
    ("offset_s", "active"),
    [(-0.001, False), (0, True), (29.999, True), (30, False)],
)
def test_grant_is_active_half_open(offset_s: float, active: bool) -> None:
    grant = examples()["ConfirmGrant"]
    assert grant.is_active(NOW + dt.timedelta(seconds=offset_s)) is active


def test_egress_grant_needs_a_purpose() -> None:
    with pytest.raises(ValidationError):
        examples()["EgressGrant"].model_validate(
            examples()["EgressGrant"].model_dump() | {"purposes": frozenset()}
        )


def test_egress_grant_only_for_find() -> None:
    payload = examples()["EgressGrant"].model_dump() | {"skill": "chat"}
    with pytest.raises(ValidationError):
        examples()["EgressGrant"].model_validate(payload)


def test_consent_grant_validates_name() -> None:
    with pytest.raises(ValidationError, match="not a name"):
        identity.ConsentGrant(
            session_id=ID, track_id=1, name="yes", utterance_id=ID, issued_at=NOW, expires_at=LATER
        )


# ----------------------------------------------------------------------------- identity


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("sam", "Sam"),
        ("  mary   jane ", "Mary Jane"),
        ("SAM", "Sam"),
        ("McDonald", "McDonald"),
        ("o'neil", "O'Neil"),
        ("Jean-Luc", "Jean-Luc"),
        ("José", "José"),
        ("Ana Maria Lopez", "Ana Maria Lopez"),
        ("A" * 20, "A" + "a" * 19),
    ],
)
def test_valid_names(raw: str, expected: str) -> None:
    assert identity.normalise_person_name(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "yes",
        "Pico",
        "my name",
        "Sam 2",
        "R2-D2",
        "-Sam",
        "a b c d",
        "A" * 21,
        "Abcdefghij Abcdefghij Abcdefghij",  # 32 chars
        "Robert'); DROP TABLE",
    ],
)
def test_invalid_names(raw: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 — several distinct messages
        identity.normalise_person_name(raw)


@given(st.text(max_size=60))
def test_name_validator_is_idempotent_or_rejects(raw: str) -> None:
    try:
        name = identity.normalise_person_name(raw)
    except ValueError:
        return
    assert identity.normalise_person_name(name) == name
    assert len(name) <= identity.MAX_NAME_CHARS


def test_known_face_needs_identity() -> None:
    with pytest.raises(ValidationError, match="known face needs"):
        known_face(name=None)


@pytest.mark.parametrize("match", [identity.FaceMatch.UNCERTAIN, identity.FaceMatch.UNKNOWN])
@pytest.mark.parametrize(
    "leak",
    [{"person_id": ID}, {"name": "Sam"}, {"role": identity.PersonRole.GUEST}, {"times_seen": 1}],
)
def test_unknown_or_uncertain_face_carries_no_identity(
    match: identity.FaceMatch, leak: dict[str, Any]
) -> None:
    anonymous = {"person_id": None, "name": None, "role": None, "times_seen": 0, "last_seen": None}
    with pytest.raises(ValidationError, match="only a known face"):
        known_face(match=match, **(anonymous | leak))


def test_low_quality_face_must_be_unknown() -> None:
    with pytest.raises(ValidationError, match="quality"):
        known_face(quality_ok=False)


def test_anonymous_face_is_valid() -> None:
    seen = known_face(
        match=identity.FaceMatch.UNCERTAIN,
        person_id=None,
        name=None,
        role=None,
        times_seen=0,
        last_seen=None,
    )
    assert seen.name is None


def test_face_seen_event_roundtrip() -> None:
    seen = known_face()
    event = seen.to_event()
    assert event.type is events.EventType.FACE_DETECTED
    assert (
        identity.FaceSeen.from_event(events.RobotEvent.model_validate_json(event.model_dump_json()))
        == seen
    )


def test_face_lost_event_roundtrip() -> None:
    lost = identity.FaceLost(ts=NOW, track_id=3, seen_s=1.5)
    assert identity.FaceLost.from_event(lost.to_event()) == lost


def test_from_event_checks_type() -> None:
    lost_event = identity.FaceLost(ts=NOW, track_id=3, seen_s=1.5).to_event()
    with pytest.raises(ValueError, match="expected face_detected"):
        identity.FaceSeen.from_event(lost_event)
    with pytest.raises(ValueError, match="expected face_lost"):
        identity.FaceLost.from_event(known_face().to_event())


@pytest.mark.parametrize(
    ("outcome", "with_person", "ok"),
    [
        (identity.EnrollOutcome.ENROLLED, True, True),
        (identity.EnrollOutcome.MERGED, True, True),
        (identity.EnrollOutcome.ENROLLED, False, False),
        (identity.EnrollOutcome.DENIED, True, False),
        (identity.EnrollOutcome.LOW_QUALITY, False, True),
    ],
)
def test_enroll_result_person_iff_success(
    outcome: identity.EnrollOutcome, with_person: bool, ok: bool
) -> None:
    person = examples()["PersonSummary"] if with_person else None
    if ok:
        assert identity.EnrollResult(outcome=outcome, person=person).outcome is outcome
    else:
        with pytest.raises(ValidationError):
            identity.EnrollResult(outcome=outcome, person=person)
