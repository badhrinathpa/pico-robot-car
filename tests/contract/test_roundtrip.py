"""Every contract shape survives a JSON round trip unchanged."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from pico_contracts import voice
from pico_contracts.registry import MODELS, UNIONS, json_schemas
from pico_contracts.safety_rpc import SAFETY_REQUEST, HelloRequest, ResumeRequest
from tests.contract.examples import examples

EXAMPLES = examples()


def test_every_registered_shape_has_an_example() -> None:
    assert set(EXAMPLES) == set(json_schemas())


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.__name__)
def test_model_json_roundtrip(model: type[BaseModel]) -> None:
    original = EXAMPLES[model.__name__]
    assert model.model_validate_json(original.model_dump_json()) == original


@pytest.mark.parametrize("name", sorted(UNIONS))
def test_union_json_roundtrip(name: str) -> None:
    adapter = UNIONS[name]
    original = EXAMPLES[name]
    assert adapter.validate_json(adapter.dump_json(original)) == original


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.__name__)
def test_models_are_frozen(model: type[BaseModel]) -> None:
    instance = EXAMPLES[model.__name__]
    field = next(iter(model.model_fields))
    with pytest.raises(ValidationError):
        setattr(instance, field, getattr(instance, field))


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.__name__)
def test_unknown_fields_are_rejected(model: type[BaseModel]) -> None:
    payload: dict[str, Any] = EXAMPLES[model.__name__].model_dump(mode="json")
    with pytest.raises(ValidationError, match="extra"):
        model.model_validate(payload | {"surprise": 1})


@pytest.mark.parametrize(
    "raw",
    [
        b'{"type":"utterance","payload":{"id":"00000000-0000-4000-8000-000000000001",'
        b'"ts":"2027-01-04T12:00:00Z","text":"hi","stt_confidence":0.9,"in_follow_up":false}}',
        b'{"type":"ping"}',
        b'{"type":"state","payload":{"state":"SPEAKING"}}',
    ],
)
def test_voice_messages_parse_from_wire(raw: bytes) -> None:
    assert voice.VOICE_MESSAGE.validate_json(raw) is not None


def test_unknown_voice_message_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        voice.VOICE_MESSAGE.validate_json(b'{"type":"audio","payload":{}}')


def test_safety_request_dispatches_on_op() -> None:
    request = SAFETY_REQUEST.validate_json(b'{"op":"hello","version":"1.0","client":"body"}')
    assert isinstance(request, HelloRequest)


def test_unknown_safety_op_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SAFETY_REQUEST.validate_json(b'{"op":"resume_without_token"}')


def test_resume_token_is_not_in_repr() -> None:
    request = ResumeRequest(human_token="s3cret-human-token-123")
    assert "s3cret" not in repr(request)
