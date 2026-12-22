"""Write the JSON-schema snapshot of every contract shape.

Run only after bumping ``CONTRACT_VERSION`` (``make snapshots``). The contract test
compares the live schemas against this file and fails on any unversioned change.
"""

from __future__ import annotations

import json
from pathlib import Path

from pico_contracts.registry import json_schemas
from pico_contracts.version import CONTRACT_VERSION

SNAPSHOT = Path(__file__).resolve().parents[1] / "tests" / "contract" / "snapshots" / "schemas.json"


def render() -> str:
    """Return the snapshot file contents for the current contracts."""
    payload = {"contract_version": CONTRACT_VERSION, "schemas": json_schemas()}
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    """Write the snapshot file."""
    SNAPSHOT.write_text(render(), encoding="utf-8")
    print(f"wrote {SNAPSHOT} (contract {CONTRACT_VERSION})")


if __name__ == "__main__":
    main()
