"""Fail if any module's radon maintainability index is below its required minimum.

The minimum and any written exemptions live in ``[tool.pico.mi]`` in pyproject.toml.
An exempted module must still score at least ``exempt_floor``.
"""

from __future__ import annotations

import sys
import tomllib
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from radon.metrics import mi_visit

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class MiPolicy:
    """Required MI per module."""

    minimum: float
    exempt_floor: float
    exemptions: dict[str, str]  # glob (relative to repo root) -> written justification

    def required(self, relative: str) -> float:
        """Return the MI a module at ``relative`` must reach."""
        exempt = any(fnmatch(relative, pattern) for pattern in self.exemptions)
        return self.exempt_floor if exempt else self.minimum


def load_policy(pyproject: Path) -> MiPolicy:
    """Read ``[tool.pico.mi]`` from ``pyproject``."""
    config = tomllib.loads(pyproject.read_text(encoding="utf-8"))["tool"]["pico"]["mi"]
    return MiPolicy(config["min"], config["exempt_floor"], dict(config.get("exemptions", {})))


def failures(roots: list[Path], policy: MiPolicy) -> list[str]:
    """Return one message per module under ``roots`` that misses its required MI."""
    messages = []
    for path in sorted(p for root in roots for p in root.rglob("*.py")):
        relative = path.resolve().relative_to(ROOT).as_posix()
        score = mi_visit(path.read_text(encoding="utf-8"), multi=True)
        if score < policy.required(relative):
            messages.append(f"MI {score:.1f} < {policy.required(relative)}: {relative}")
    return messages


def main() -> int:
    """Check every root given on the command line; return a process exit code."""
    problems = failures([Path(arg) for arg in sys.argv[1:]], load_policy(ROOT / "pyproject.toml"))
    print("\n".join(problems) or "MI ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
