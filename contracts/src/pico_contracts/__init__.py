"""Pico wire contracts: frozen Pydantic models shared by every component.

Changing any schema requires bumping ``CONTRACT_VERSION`` and regenerating the
snapshots (``make snapshots``); CI fails otherwise.
"""

from pico_contracts.version import CONTRACT_VERSION, is_compatible

__all__ = ["CONTRACT_VERSION", "is_compatible"]
