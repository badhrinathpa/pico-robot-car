"""A schema change without a CONTRACT_VERSION bump fails CI (DESIGN §3)."""

from __future__ import annotations

import json

from pico_contracts.version import CONTRACT_VERSION
from scripts.snapshot_schemas import SNAPSHOT, render


def test_snapshot_matches_live_schemas() -> None:
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    live = json.loads(render())
    if stored["schemas"] != live["schemas"]:
        assert stored["contract_version"] != CONTRACT_VERSION, (
            "Contract schemas changed but CONTRACT_VERSION was not bumped. "
            "Bump it, then run `make snapshots`."
        )
        raise AssertionError("CONTRACT_VERSION bumped: run `make snapshots` to record it")
    assert stored["contract_version"] == CONTRACT_VERSION
