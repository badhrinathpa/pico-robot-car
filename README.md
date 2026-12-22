# Pico

A SunFounder PiCar-X robot with a laptop brain: morning brief, greeter and
conversation, and Fetch & Find. Design docs live in [`docs/`](docs/) — start with
[`docs/PLAN.md`](docs/PLAN.md).

## Layout

| Path | Package | Status |
|---|---|---|
| `contracts/` | `pico_contracts` — frozen wire models shared by every component | Phase 0.2 |
| `edge/hal`, `edge/safety`, `edge/body` | Pi side | later phases |
| `brain/*` | Air side | later phases |
| `sim/` | simulator | Phase 0.3 |

## Develop

Requires [uv](https://docs.astral.sh/uv/). The workspace targets Python 3.11 (the
Pi's Bookworm system Python); brain images run the same code on 3.12.

```bash
make sync     # create .venv with every workspace package + dev tools
make check    # lint, mypy --strict, tests + coverage >= 85 %, radon grade A, import rules
uv run pre-commit install
```

Changing a contract schema: bump `CONTRACT_VERSION` in
`contracts/src/pico_contracts/version.py`, then `make snapshots`. CI fails on any
schema change without a version bump.
