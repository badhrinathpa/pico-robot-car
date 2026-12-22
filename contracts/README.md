# pico-contracts

Frozen Pydantic v2 models for every message that crosses a process boundary in
Pico (DESIGN §3). Every other package depends on this one; this one depends only on
Pydantic and the standard library.

## Rules

* Every model is immutable, rejects unknown fields, and rejects NaN/inf.
* Top-level wire messages carry `v` (contract version). A message whose major version
  differs from ours fails to parse (fail closed).
* All timestamps must be timezone-aware (UTC on the wire).
* No model has a numeric-array field longer than 4. In particular face embeddings
  can never be put on the wire (`tests/contract/test_no_embeddings.py`).
* Cross-field rules live in validators: wheel motion needs a lease and a duration,
  find frames must be face-blurred, only a `known` face may carry a name, grants have a
  positive time window, and person names pass `normalise_person_name`.

## Modules

| Module | Contents |
|---|---|
| `version` | `CONTRACT_VERSION`, `is_compatible()` |
| `motion`, `sensors`, `events` | motion commands/results, `RobotStatus`, `RobotEvent` |
| `voice` | `Utterance`, `SpeakRequest`, `SpeakDone`, WebSocket envelopes (`VOICE_MESSAGE`) |
| `vision`, `find` | `Frame`, `Detection`, find-skill models |
| `brief`, `memory` | morning brief and project log |
| `egress` | `EgressGrant`, `ConfirmGrant` |
| `identity` | greeter: `FaceSeen`, `FaceLost`, `PersonSummary`, `EnrollResult`, `ConsentGrant`, `ForgetGrant`, `NameCapture`, `normalise_person_name` |
| `safety_rpc` | JSON-lines protocol on the safety daemon socket (`SAFETY_REQUEST`) |
| `registry` | every shape, for snapshots and round-trip tests |

## Changing a contract

1. Edit the model and bump `CONTRACT_VERSION` (major for breaking changes).
2. `make snapshots` to record the new JSON schemas.
3. Update DESIGN §3 in the same PR.
