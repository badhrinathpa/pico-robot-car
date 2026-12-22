"""Contract version and the compatibility rule used by every handshake."""

from __future__ import annotations

import re

CONTRACT_VERSION = "1.0"
VERSION_PATTERN = r"^\d+\.\d+$"
_VERSION_RE = re.compile(VERSION_PATTERN)


def major(version: str) -> int:
    """Return the major component of a ``MAJOR.MINOR`` version string.

    Raises:
        ValueError: if ``version`` is not of the form ``MAJOR.MINOR``.
    """
    if not _VERSION_RE.match(version):
        raise ValueError(f"invalid contract version: {version!r}")
    return int(version.split(".", 1)[0])


def is_compatible(peer_version: str, own_version: str = CONTRACT_VERSION) -> bool:
    """Return True iff the peer speaks the same contract major version.

    Malformed versions are incompatible (fail closed).
    """
    try:
        return major(peer_version) == major(own_version)
    except ValueError:
        return False
