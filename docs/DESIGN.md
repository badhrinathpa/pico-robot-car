# Pico — Detailed Design

> Read [`ARCHITECTURE.md`](ARCHITECTURE.md) first. This document specifies every
> interface, schema, state machine, message flow, config file and deployment artifact
> needed to build Pico. Anything here that changes after sign-off must be changed here
> first (this file + `contracts/` are the source of truth).

## Contents

1. [Glossary](#1-glossary)
2. [Repository layout](#2-repository-layout)
3. [Shared contracts](#3-shared-contracts-pico_contracts)
4. [Hardware abstraction layer](#4-hardware-abstraction-layer-pico_hal)
5. [Safety daemon](#5-safety-daemon-pico_safety)
6. [Body server](#6-body-server-pico_body)
7. [Voice gateway](#7-voice-gateway-pico_voice)
8. [Brain: ADK agents](#8-brain-adk-agents-pico_agents)
9. [Guards](#9-guards-pico_guards)
10. [Model router](#10-model-router-pico_models)
11. [Memory MCP](#11-memory-mcp)
12. [Info MCP](#12-info-mcp)
13. [Dashboard](#13-dashboard)
14. [Sequence diagrams](#14-sequence-diagrams)
15. [Configuration](#15-configuration)
16. [Deployment artifacts](#16-deployment-artifacts)
17. [Simulator](#17-simulator-pico_sim)
18. [Observability](#18-observability)
19. [Test design](#19-test-design)
20. [Conventions](#20-conventions)

---

## 1. Glossary

| Term | Meaning |
|---|---|
| **Body** | Everything on the Pi: safety daemon + body pod. |
| **Brain** | Everything on the Air: ADK agents, guards, MCP services, dashboard, voice gateway. |
| **Safety daemon** | `pico-safety` systemd service; the only process allowed to drive actuators. |
| **Motion lease** | Short-lived token (1 s TTL) the brain must keep renewing for motion to continue. |
| **E-STOP (latched)** | Motors zeroed and all motion refused until a *human* resumes. |
| **EgressGrant** | Session-scoped permission letting find-frames go to the cloud. |
| **ConfirmGrant** | Session-scoped proof that the user said "yes" to driving. |
| **Skill** | A top-level capability: `morning_brief`, `find_object`, `memory`, `chat`, `greeter`. |
| **Session** | One conversational episode: from wake word/face event until idle. |
| **Cue** | Short sound played on the robot speaker (`awake`, `hello`, `found`, `stop`, `goodnight`). |
| **Track** | One face followed across frames by FaceWatch (`track_id`, Pi-local integer). Ends 3 s after the face disappears. |
| **Primary face** | The track Pico looks at and assumes is speaking: largest box, ties broken by closeness to the frame centre. |
| **Person** | A gallery entry on the Pi: `person_id`, name, role (`owner`/`guest`), first/last seen, times seen, and ≤ 10 encrypted embeddings. |
| **Gallery** | The Pi-local encrypted SQLite store of persons. Never leaves the Pi. |
| **ConsentGrant** | Session-scoped proof that the person in a specific track said "yes" to being remembered under a specific name. |
| **ForgetGrant** | Session-scoped proof that the user confirmed "forget me" for the currently recognised person. |
| **Show mode** | Voice profile `show`: speakerphone beside the robot instead of headphones, so guests can talk to Pico. |

---

## 2. Repository layout

```text
pico/
├── pyproject.toml                 # uv workspace root (members below)
├── uv.lock
├── contracts/                     # pico_contracts  (py>=3.11) — FROZEN after Phase 0
│   └── src/pico_contracts/{_base,motion,sensors,events,voice,vision,find,brief,memory,egress,identity,safety_rpc,registry,version}.py
├── edge/
│   ├── hal/                       # pico_hal: interfaces + real (robot_hat/picarx/picamera2) + sim
│   ├── safety/                    # pico_safety: daemon (systemd, host venv, py3.11)
│   │   └── src/pico_safety/{main,state_machine,rules,watchdog,sensors_loop,power,socket_server,config}.py
│   └── body/                      # pico_body: MCP server + streams (k3s pod, py3.11)
│       └── src/pico_body/{app,mcp_tools,macros,camera_hub,face_watch,face_tracker,face_id,gallery,blur,streams,safety_client,auth}.py
├── brain/
│   ├── agents/                    # pico_agents (py3.12)
│   │   ├── src/pico_agents/{app,runner,prerouter,identity_router,supervisor,morning,find_controller,greeter_controller,name_capture,memory_agent,chat_agent,session_state}.py
│   │   └── prompts/{persona,self_facts,supervisor,brief_writer,target_parser,scene_judge,search_strategist,find_reporter,name_extractor,memory,chat}.md
│   ├── guards/                    # pico_guards: motion_guard, egress_filter, identity_guard, output_validator, budgets, allowlist
│   ├── models/                    # pico_models: RoutedLlm, circuit breaker, capability registry
│   ├── voice/                     # pico_voice (native, launchd): wake, vad, stt, tts, turn_fsm, stop_spotter, ws_server
│   ├── memory_mcp/                # pico_memory_mcp
│   ├── info_mcp/                  # pico_info_mcp
│   └── dashboard/                 # pico_dashboard (FastAPI + static JS)
├── sim/                           # pico_sim: 2D room, sim drivers, fake camera, scenario files
├── deploy/
│   ├── docker/{body,brain,dashboard,memory_mcp,info_mcp}.Dockerfile
│   ├── helm/pico-edge/            # chart for the Pi
│   ├── helm/pico-brain/           # chart for the Air (brain, dashboard, memory-mcp, info-mcp, searxng)
│   ├── systemd/{pico-safety.service,pico-safety-stop.sh}
│   ├── launchd/com.pico.voice.plist
│   └── scripts/{make-ca.sh,install-pi.sh,install-air.sh,create-secrets.sh}
├── config/{safety.yaml,pico.yaml,feeds.yaml,greetings.yaml}
├── tests/{unit,contract,integration,e2e,hil,evals}/
├── .github/workflows/{ci.yml,images.yml}
└── docs/
```

Dependency rule: `contracts` ← `hal` ← `safety`/`body`; `contracts` ← `guards`/`models`
← `agents`. No package imports another package's private modules. Enforced by
`import-linter` in CI.

---

## 3. Shared contracts (`pico_contracts`)

All messages are Pydantic v2 models, `model_config = ConfigDict(frozen=True,
extra="forbid")`. Wire format: JSON. Every envelope carries `v` (contract major
version) and `ts` (UTC ISO-8601).

```python
# version.py
CONTRACT_VERSION = "1.0"

# motion.py
class MotionKind(StrEnum):
    DRIVE = "drive"            # straight, signed speed
    ARC = "arc"                # drive with steering angle
    STEER = "steer"            # steering servo only (wiggle)
    PAN_TILT = "pan_tilt"      # camera servos only
    STOP = "stop"

class MotionCommand(BaseModel):
    v: str = CONTRACT_VERSION
    id: UUID
    kind: MotionKind
    speed: int = Field(0, ge=-100, le=100)          # caps applied by daemon
    steer_deg: float = Field(0, ge=-45, le=45)
    pan_deg: float | None = Field(None, ge=-90, le=90)
    tilt_deg: float | None = Field(None, ge=-45, le=70)
    duration_ms: int = Field(0, ge=0, le=5000)      # daemon clamps to max_move_ms
    lease_id: UUID | None = None                     # required for DRIVE/ARC

class MotionOutcome(StrEnum):
    COMPLETED = "completed"; CLAMPED = "clamped"; REFUSED = "refused"; INTERRUPTED = "interrupted"

class MotionResult(BaseModel):
    v: str = CONTRACT_VERSION
    command_id: UUID
    outcome: MotionOutcome
    reason: str | None = None        # e.g. "obstacle_18cm", "estop_latched", "lease_expired"
    executed_ms: int
    applied_speed: int
    applied_steer_deg: float

# sensors.py
class SafetyState(StrEnum):
    BOOT="boot"; LOCKED="locked"; READY="ready"; MOVING="moving"; ESTOP="estop"; SHUTTING_DOWN="shutting_down"

class RobotStatus(BaseModel):
    v: str = CONTRACT_VERSION
    ts: datetime
    safety_state: SafetyState
    estop_reason: str | None
    battery_v: float
    battery_pct: int
    distance_cm: float | None        # None = sensor fault
    grayscale: tuple[int, int, int] | None
    pan_deg: float; tilt_deg: float; steer_deg: float
    camera_ok: bool
    cpu_temp_c: float
    lease_active: bool
    uptime_s: int

# events.py
class EventType(StrEnum):
    ROBOT_READY="robot_ready"; FACE_DETECTED="face_detected"; FACE_LOST="face_lost"
    ESTOP="estop"; RESUMED="resumed"
    BATTERY_LOW="battery_low"; SHUTDOWN_PENDING="shutdown_pending"; OBSTACLE="obstacle"; FAULT="fault"
# face_detected / face_lost carry identity.FaceSeen / identity.FaceLost in `data` (flat fields)

class RobotEvent(BaseModel):
    v: str = CONTRACT_VERSION
    ts: datetime
    type: EventType
    data: dict[str, str | float | int | bool] = {}

# voice.py
class Utterance(BaseModel):          # voice gateway -> brain
    v: str = CONTRACT_VERSION
    id: UUID; ts: datetime
    text: str = Field(max_length=1000)
    stt_confidence: float = Field(ge=0, le=1)
    in_follow_up: bool               # true if captured in the 10 s window (no wake word)

class SpeakRequest(BaseModel):       # brain -> voice gateway
    v: str = CONTRACT_VERSION
    id: UUID
    text: str = Field(max_length=2000)   # plain text only (validated upstream)
    interruptible: bool = True
    open_follow_up: bool = True
    follow_up_s: int = Field(10, ge=0, le=30)          # greeter conversation mode uses 20
    expect: Literal["any", "short"] = "any"            # "short": accept 1-word replies (name, yes/no)

class SpeakDone(BaseModel):
    id: UUID; interrupted: bool

# vision.py
class Frame(BaseModel):
    id: UUID; ts: datetime
    jpeg_b64: str                    # <= 640 px long edge, quality 70
    pan_deg: float; tilt_deg: float
    faces_blurred: bool
    purpose: Literal["find_scan", "find_verify", "dashboard"]

class Detection(BaseModel):          # scene_judge output, per frame
    frame_id: UUID
    present: bool
    confidence: float = Field(ge=0, le=1)
    bbox: tuple[float, float, float, float] | None   # normalised x0,y0,x1,y1
    location_hint: str = Field(max_length=120)       # "on the floor left of the couch"

# find.py
class TargetDescriptor(BaseModel):
    name: str = Field(max_length=40)          # "mug"
    attributes: list[str] = Field(max_length=5)   # ["red", "ceramic"]
    floor_level_plausible: bool

class SearchActionType(StrEnum):
    RESCAN_TILT_UP="rescan_tilt_up"; RESCAN_TILT_DOWN="rescan_tilt_down"
    ADVANCE="advance"; REVERSE="reverse"
    TURN_LEFT="turn_left"; TURN_RIGHT="turn_right"
    GIVE_UP="give_up"

class SearchAction(BaseModel):                 # search_strategist output
    action: SearchActionType
    distance_cm: int | None = Field(None, ge=5, le=60)
    turn_deg: Literal[45, 90] | None = None
    rationale: str = Field(max_length=200)

class FindPhase(StrEnum):
    IDLE="idle"; PARSE="parse"; CONFIRM="confirm"; SCAN="scan"; DECIDE="decide"; MOVE="move"
    APPROACH="approach"; VERIFY="verify"; FOUND="found"; NOT_FOUND="not_found"; ABORTED="aborted"

class FindOutcome(BaseModel):
    session_id: UUID; target: TargetDescriptor
    phase: Literal[FindPhase.FOUND, FindPhase.NOT_FOUND, FindPhase.ABORTED]
    reason: str
    location_hint: str | None; photo_frame_id: UUID | None
    moves_used: int; elapsed_s: float

# brief.py
class Section(StrEnum):
    HEALTH="health"; NEWS="news"; WEATHER="weather"; PROJECT="project"

class BriefContext(BaseModel):
    date: date
    health: RobotStatus | None
    headlines: list[Headline]            # Headline(title, source, url, published)
    weather: WeatherSummary | None       # (temp_c, high_c, low_c, condition, precip_pct)
    last_sessions: list[LogEntry]
    next_steps: list[str]
    missing: list[Section]

class BriefScript(BaseModel):
    text: str = Field(max_length=1800)   # validated: plain text, <= 230 words
    word_count: int
    sections_covered: list[Section]

# memory.py
class LogEntry(BaseModel):
    id: int | None; ts: datetime; text: str = Field(max_length=2000); tags: list[str] = []

# egress.py
class EgressGrant(BaseModel):
    session_id: UUID; skill: Literal["find_object"]; purposes: set[str]
    issued_at: datetime; expires_at: datetime   # = find budget + 30 s

class ConfirmGrant(BaseModel):
    session_id: UUID; skill: str; utterance_id: UUID; issued_at: datetime; expires_at: datetime

# identity.py  — NO model in this file (or anywhere in contracts) has an embedding field
class FaceMatch(StrEnum):
    KNOWN = "known"; UNCERTAIN = "uncertain"; UNKNOWN = "unknown"

class PersonRole(StrEnum):
    OWNER = "owner"; GUEST = "guest"

class FaceSeen(BaseModel):              # body -> brain, payload of event face_detected
    v: str = CONTRACT_VERSION
    ts: datetime
    track_id: int = Field(ge=0)
    match: FaceMatch
    quality_ok: bool                    # False: no crop passed the quality gate in 3 s
    person_id: UUID | None              # only when match == KNOWN
    name: str | None = Field(None, max_length=30)    # only when match == KNOWN
    role: PersonRole | None             # only when match == KNOWN
    times_seen: int = Field(0, ge=0)
    last_seen: datetime | None
    bbox_area: float = Field(ge=0, le=1)             # fraction of the frame
    other_faces: int = Field(0, ge=0)                # extra faces in view (not tracked as primary)

class FaceLost(BaseModel):              # body -> brain, payload of event face_lost
    v: str = CONTRACT_VERSION
    ts: datetime; track_id: int; seen_s: float

class PersonSummary(BaseModel):         # the only identity shape that leaves the Pi
    person_id: UUID; name: str = Field(max_length=30); role: PersonRole
    first_seen: datetime; last_seen: datetime; times_seen: int

class EnrollOutcome(StrEnum):
    ENROLLED="enrolled"; MERGED="merged"; NOT_MATCHED="not_matched"; TRACK_LOST="track_lost"
    LOW_QUALITY="low_quality"; GALLERY_FULL="gallery_full"; DISABLED="disabled"; DENIED="denied"

class EnrollResult(BaseModel):
    outcome: EnrollOutcome
    person: PersonSummary | None

class ConsentGrant(BaseModel):          # issued by PreRouter on a "yes" to the consent question
    session_id: UUID; track_id: int; name: str = Field(max_length=30)
    utterance_id: UUID; issued_at: datetime; expires_at: datetime   # TTL 30 s

class ForgetGrant(BaseModel):           # issued by PreRouter on a "yes" to "forget you?"
    session_id: UUID; person_id: UUID; utterance_id: UUID; issued_at: datetime; expires_at: datetime

class NameCapture(BaseModel):           # name_extractor output (then re-validated, §8.8)
    name: str | None = Field(None, max_length=30)
```

Contract tests (`tests/contract/`) round-trip every model and pin a JSON-Schema
snapshot; a schema diff fails CI unless `CONTRACT_VERSION` is bumped. A dedicated
test walks every contract schema and fails if any field is an array of numbers longer
than 4 (the "no embeddings on the wire" invariant).

**As built (Phase 0.2, contract 1.0)**: `contracts/src/pico_contracts/` is the source
of truth; the sketch above is a summary. The code differs from the sketch in these ways:

* `_base.PicoModel` also sets `allow_inf_nan=False`. Top-level messages extend
  `VersionedModel`, whose `v` validator **rejects a different major version at parse
  time**. `v` was added to `SpeakDone`, `Frame`, `FindOutcome`, `FaceSeen`,
  `FaceLost` and `EnrollResult`. All timestamps are `AwareDatetime` (naive datetimes are rejected).
* Cross-field validators: DRIVE/ARC need `lease_id` and `duration_ms > 0`; PAN_TILT
  needs an angle; a non-completed `MotionResult` needs a `reason`; `estop_reason` is set
  exactly in ESTOP; find frames must be `faces_blurred`; `Detection.bbox` is ordered
  and normalised; `SearchAction` parameters must match the action; FOUND needs a
  `location_hint`; grants (`TimeWindow`) need `expires_at > issued_at` and expose
  `is_active(now)` (half-open); only a KNOWN `FaceSeen` may carry identity, and
  `quality_ok=False` forces UNKNOWN; `EnrollResult.person` is set exactly for
  enrolled/merged.
* `identity.normalise_person_name` (the §8.8 name rules) is shared by the brain and
  the Pi. `PersonSummary.name`, `FaceSeen.name` and `ConsentGrant.name` use it.
  `NameCapture` stays loose by design.
* `RobotEvent.data` values may be `None` (face payloads). `FaceSeen.to_event()` /
  `from_event()` convert to and from `face_detected` events, and `FaceLost` does the same for `face_lost`.
* Added `brief.Headline`, `brief.WeatherSummary`, `vision.SceneVerdict` (≤ 7
  detections), `voice.VoiceState` and the §7.3 WebSocket envelopes (`VOICE_MESSAGE`
  adapter, discriminated on `type`).
* `safety_rpc` defines the §5.4 socket protocol (`SAFETY_REQUEST` adapter,
  discriminated on `op`). The motion request body is `{op:"motion", command:
  MotionCommand}`. Replies are `HelloReply`, `StateReply`, `LeaseReply`, `OkReply`,
  `MotionResult`, `RobotStatus` and `ErrorReply`. Unparseable requests get an `ErrorReply`.
* The JSON-schema snapshot is at `tests/contract/snapshots/schemas.json` (`make snapshots`).

---

## 4. Hardware abstraction layer (`pico_hal`)

```python
class MotorDriver(Protocol):
    def set_speed(self, speed: int) -> None: ...      # -100..100, both wheels
    def stop(self) -> None: ...

class ServoDriver(Protocol):
    def set_angle(self, channel: Literal["steer", "pan", "tilt"], deg: float) -> None: ...

class RangeSensor(Protocol):
    def read_cm(self) -> float: ...                   # raises SensorError

class GrayscaleSensor(Protocol):
    def read(self) -> tuple[int, int, int]: ...

class BatteryMonitor(Protocol):
    def read_volts(self) -> float: ...

class Camera(Protocol):
    def frame(self) -> np.ndarray: ...                # BGR, 640x480
    def close(self) -> None: ...

class Speaker(Protocol):
    def play_wav(self, path: Path) -> None: ...

class UserButton(Protocol):
    def pressed(self) -> bool: ...
```

Implementations: `pico_hal.real` (robot_hat `Motor`, `Servo`, `Ultrasonic`, `ADC`
for battery/grayscale, `Pin("SW")` for the USR button; picamera2 for camera; ALSA via
`aplay` for speaker after `robot_hat.enable_speaker()`), and `pico_hal.sim` (backed by
`pico_sim.World`). Selected by `PICO_HAL=real|sim`.

Calibration (`config/safety.yaml → calibration`): steering/pan/tilt zero offsets
(from SunFounder calibration), `cm_per_s_at_speed_30` measured on your floor in
Phase 1, grayscale floor baseline.

---

## 5. Safety daemon (`pico_safety`)

### 5.1 Responsibilities

Single owner of motors, steering servo, pan/tilt servos, ultrasonic, grayscale,
battery ADC and the HAT USR button. Runs a 50 Hz control loop. Accepts commands only
over the local Unix socket `/run/pico/safety.sock` (mode 0660, group `pico`).

### 5.2 State machine

```mermaid
stateDiagram-v2
    [*] --> BOOT
    BOOT --> LOCKED: hardware init ok (motors zeroed)
    BOOT --> ESTOP: hardware init fails
    LOCKED --> READY: body hello (compatible version) + heartbeat
    READY --> MOVING: valid DRIVE/ARC with lease
    MOVING --> READY: duration elapsed / STOP cmd
    MOVING --> READY: lease expired (stop, reason=lease_expired)
    READY --> LOCKED: body heartbeat lost > 1 s
    MOVING --> LOCKED: body heartbeat lost > 1 s (stop)
    READY --> ESTOP: estop (button / API / sensor fault / cliff)
    MOVING --> ESTOP: estop / obstacle < stop distance / sensor fault / cliff
    ESTOP --> READY: human resume (button long-press or HUMAN token) AND sensors healthy
    READY --> SHUTTING_DOWN: prepare_shutdown / battery critical
    LOCKED --> SHUTTING_DOWN: battery critical
    ESTOP --> SHUTTING_DOWN: battery critical
    SHUTTING_DOWN --> [*]: systemctl poweroff
```

`PAN_TILT` and `STEER` commands are accepted in `READY` (no lease needed: no wheel
motion). Nothing is accepted in `LOCKED`, `ESTOP`, `SHUTTING_DOWN` except `status`,
`hello`, `heartbeat`, `resume` (HUMAN only) and `prepare_shutdown`.

### 5.3 Rules (evaluated every tick, fail closed)

| ID | Rule | Default | On violation |
|---|---|---|---|
| R1 | `|speed| ≤ max_speed` | 40 | clamp, outcome `clamped` |
| R2 | reverse speed ≤ `max_reverse_speed`; reverse duration ≤ distance cap | 20 / 25 cm | clamp |
| R3 | `|steer| ≤ max_steer_deg`; pan/tilt within limits | 30° ; pan ±80°, tilt −30..+60° | clamp |
| R4 | duration ≤ `max_move_ms` | 2000 ms | clamp |
| R5 | forward motion only if `distance ≥ stop_distance_cm` | 20 cm | refuse / stop → ESTOP if already moving |
| R6 | forward speed halved if `distance < slow_distance_cm` | 40 cm | clamp |
| R7 | grayscale below `cliff_threshold` on any channel | calibrated | stop → ESTOP(`cliff`) |
| R8 | DRIVE/ARC need lease valid (renewed ≤ `lease_ttl_ms`) | 1000 ms | refuse / stop |
| R9 | body heartbeat within `heartbeat_timeout_ms` | 1000 ms | stop → LOCKED |
| R10 | any sensor read raises / returns NaN 3× consecutive | — | stop → ESTOP(`sensor_fault`) |
| R11 | USR button short press | — | ESTOP(`button`) |
| R12 | battery < `battery_warn_v` for 10 s | 7.0 V | event `battery_low` |
| R13 | battery < `battery_shutdown_v` for 10 s | 6.6 V | SHUTTING_DOWN |
| R14 | command rate ≤ 20 / s | — | refuse (`rate_limited`) |

### 5.4 Socket protocol (JSON lines)

| Request `op` | Body | Response |
|---|---|---|
| `hello` | `{version, client:"body"}` | `{ok, daemon_version, state}`; mismatched major → `{ok:false}` |
| `heartbeat` | `{}` (every 250 ms) | `{state}` |
| `motion` | `{command: MotionCommand}` | `MotionResult` (returned when finished/refused) |
| `lease_open` / `lease_renew` / `lease_close` | `{lease_id}` | `{ok, expires_at}` |
| `status` | `{}` | `RobotStatus` |
| `estop` | `{reason}` | `{state:"estop"}` |
| `resume` | `{human_token}` | `{ok, state}` (token checked against daemon's file `/etc/pico/human_token`) |
| `prepare_shutdown` | `{reason}` | `{ok}` then poweroff after 5 s |
| `subscribe` | `{}` | stream of `RobotStatus` (10 Hz) + `RobotEvent` |

### 5.5 systemd unit

```ini
# /etc/systemd/system/pico-safety.service
[Unit]
Description=Pico safety daemon (sole actuator owner)
After=local-fs.target
Before=k3s.service

[Service]
Type=notify
User=pico
Group=pico
SupplementaryGroups=i2c gpio spi
ExecStartPre=/opt/pico/bin/pico-safety-stop.sh
ExecStart=/opt/pico/venv/bin/python -m pico_safety.main --config /etc/pico/safety.yaml
ExecStopPost=/opt/pico/bin/pico-safety-stop.sh
Restart=always
RestartSec=1
WatchdogSec=2
RuntimeDirectory=pico
RuntimeDirectoryMode=0750

[Install]
WantedBy=multi-user.target
```

`pico-safety-stop.sh` is ~10 lines: zero motor PWM via `robot_hat` and exit — it runs
before start and **after every stop including crashes**. `WatchdogSec` + `sd_notify`
pings from the control loop mean a hung (not crashed) daemon is also killed and the
stop script runs.

---

## 6. Body server (`pico_body`)

FastAPI app (uvicorn, TLS) on `https://pico.local:8443`, hostNetwork pod.

### 6.1 Endpoints

| Path | Auth | Purpose |
|---|---|---|
| `/mcp` | bearer `PICO_TOKEN` | MCP streamable-HTTP server (tools below) |
| `/ws/telemetry` | bearer | `RobotStatus` at 10 Hz |
| `/ws/events` | bearer | `RobotEvent` stream |
| `/video.mjpeg` | bearer | dashboard video, 10 fps, 640x480 |
| `POST /estop` | bearer | immediate E-STOP (used by dashboard & voice; also exposed as MCP tool) |
| `POST /resume` | **`PICO_HUMAN_TOKEN`** | human-only resume (not an MCP tool) |
| `GET /people`, `PATCH /people/{id}` (rename, role), `DELETE /people/{id}` | **`PICO_HUMAN_TOKEN`** | dashboard People page; returns `PersonSummary` only. Setting role `owner` is only possible here (not an MCP tool) |
| `/healthz`, `/readyz` | none | probes; ready = daemon hello ok ∧ camera ok |

### 6.2 MCP tools

| Tool | Args | Returns | Notes |
|---|---|---|---|
| `get_status` | — | `RobotStatus` | |
| `open_motion_lease` | — | `{lease_id, ttl_ms}` | brain renews via `renew_motion_lease` every 300 ms in a background task |
| `renew_motion_lease` / `close_motion_lease` | `lease_id` | `{ok}` | |
| `advance` | `distance_cm (5..60), lease_id` | `MotionResult` | converted to timed segments ≤ 2 s using calibration; re-checks distance between segments |
| `reverse` | `distance_cm (5..25), lease_id` | `MotionResult` | speed ≤ 20 |
| `turn` | `direction (left/right), degrees (45/90), lease_id` | `MotionResult` | macro: forward arc at max steer if `distance ≥ 60 cm`, else three-point turn (reverse arc + forward arc); each segment is a separate daemon command |
| `approach_bearing` | `bearing_deg (-45..45), distance_cm (10..40), lease_id` | `MotionResult` | steer toward a detected object |
| `look` | `pan_deg, tilt_deg` | `{pan, tilt}` | no lease |
| `scan` | `pan_angles: list[float] (≤ 7), tilt_deg, purpose` | `list[Frame]` | moves pan, settles 250 ms, captures, blurs faces, downsizes |
| `snapshot` | `purpose` | `Frame` | |
| `wiggle_hello` | — | `{ok}` | steer ±15° ×2, no lease |
| `play_cue` | `name (awake/hello/found/thinking/stop/goodnight)` | `{ok}` | |
| `estop` | `reason` | `{state}` | the agent may stop, never resume |
| `prepare_shutdown` | `reason` | `{ok}` | |
| `confirm_identity` | `track_id, name` | `EnrollResult` (`merged` / `not_matched` / `track_lost`) | for the *uncertain* case: if `name` equals an existing person's name (case/diacritic-insensitive) **and** the track's best similarity to that person ≥ `uncertain_min` (0.30), append the track's embeddings to that person (they consented earlier). No new person is ever created here |
| `enroll_face` | `track_id, name, consent_utterance_id` | `EnrollResult` | creates a guest person from the track's buffered embeddings (≥ 3 quality crops). Refuses if the track was lost > 60 s ago, gallery full, `greeter.enroll_guests=false`, or the track is already enrolled. The real consent check is IdentityGuard on the brain (§9.5) |
| `forget_person` | `person_id` | `{ok}` | deletes the person + embeddings, then `VACUUM` |
| `list_people` | — | `list[PersonSummary]` | names for the dashboard / debug; never embeddings |

Every tool validates args with the contract models before touching the daemon.

### 6.3 Camera hub, face-watch and blur

* `CameraHub` owns picamera2, captures continuously at 15 fps into a 1-frame ring; all
  consumers (face-watch, scan, video) read from it — the camera is opened once.
* `FaceWatch` (thread) runs when safety state is `READY` and either
  `greeter.enabled` is true (any time of day) or local time is inside
  `face_watch_window` (morning-only setups). It keeps running during greeter sessions
  (to keep looking at the person) but pauses while `find_object` owns the camera.
  YuNet on 320x240 at 5 fps; `FaceTracker` associates boxes across frames by IoU ≥ 0.3
  and assigns `track_id`s. A track becomes *stable* when detected in ≥ 4 of 5
  consecutive frames with score ≥ 0.8. For the **primary** stable track: a
  P-controller centres the face (gain 0.05 deg/px, dead-band 15 px, 10 Hz; it keeps
  following while the track lives), `wiggle_hello` and `play_cue("hello")` on the first
  stable frame, then the recogniser (§6.5) runs and `face_detected{FaceSeen}` is
  emitted. A track is lost after 3 s with no detection → `face_lost{FaceLost}`. Face
  frames are never serialised or sent anywhere.
* **Idle look-around** (greeter enabled, no face for 20 s, no session): pan sweep
  −60° → +60° at 30°/s with tilt 10°, then centre; at most once every 20 s; abort on
  the first detection. Pan/tilt only (no lease; daemon R3 caps apply).
* `blur.py`: every frame with `purpose ∈ {find_scan, find_verify}` runs YuNet and
  Gaussian-blurs each face box (+20 % margin) before encoding; sets `faces_blurred=True`.
  If YuNet errors, the frame is **dropped** (fail closed).

### 6.4 Safety client

Async client for the Unix socket: `hello` on connect (retry 0.5 s), heartbeat task
every 250 ms, reconnect on error. If the socket is down, `/readyz` fails and all motion
tools return `REFUSED(daemon_unavailable)`.

### 6.5 Face recognition and gallery (`face_id.py`, `gallery.py`)

Everything here runs inside the body pod; nothing in this section has a network path
off the Pi except `PersonSummary` / `EnrollResult` / `FaceSeen`.

**Model.** OpenCV `FaceRecognizerSF` with `face_recognition_sface_2021dec.onnx`
(128-d, ~37 MB, baked into the image), aligned with YuNet's 5 landmarks via
`alignCrop`. ~15 ms per face on a Pi 5; it runs only when a track becomes stable and
while enrolment is pending, never on every frame.

**Quality gate** (per crop; fail closed = crop ignored):

| Check | Threshold |
|---|---|
| YuNet score | ≥ 0.90 |
| face box width | ≥ 80 px in the 640x480 frame |
| frontalness (nose-to-eye-midpoint offset / inter-eye distance) | ≤ 0.35 |
| sharpness (variance of Laplacian on the crop) | ≥ 60 |

**Track embedding buffer.** For each live track, keep up to 8 quality embeddings in
RAM (newest first). Purged 60 s after the track is lost, or immediately after
`enroll_face` / `confirm_identity` consumes them. Never written to disk unless enrolled.

**Matching** (deterministic, `match(track) -> FaceSeen`), using the first 3 quality
embeddings collected within 3 s of the track becoming stable:

```text
q = l2_normalise(mean(embeddings[:3]))
for each person p: s_p = max(cosine(q, e) for e in p.embeddings)
best, second = top-2 of s_p (second = 0 if only one person)
if no quality crop in 3 s           -> UNKNOWN, quality_ok=False
elif best >= known_min (0.45) and best - second >= known_margin (0.05) -> KNOWN(best person)
elif best >= uncertain_min (0.30)   -> UNCERTAIN   (no name or id is sent)
else                                -> UNKNOWN
```

On KNOWN: `times_seen += 1`, `last_seen = now` (at most once per 10 min per person). If
`best ≥ adapt_min` (0.55) and the person's newest embedding is > 24 h old, append `q`
(ring buffer, ≤ 10 per person) so the gallery follows haircuts and lighting.

**Gallery storage.** SQLite at `/var/lib/pico/faces/gallery.db` (hostPath, dir mode
0700, owned by the body container user):

```sql
CREATE TABLE people (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'guest',
                     first_seen TEXT, last_seen TEXT, times_seen INTEGER DEFAULT 0, consent_ts TEXT NOT NULL);
CREATE TABLE embeddings (id INTEGER PRIMARY KEY, person_id TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE,
                         vec BLOB NOT NULL,      -- AES-GCM(512-byte float32[128]) with key FACE_GALLERY_KEY
                         ts TEXT NOT NULL);
```

* Encryption key `FACE_GALLERY_KEY` comes from the k8s Secret `face-key` (32 bytes).
  The whole gallery is decrypted into RAM at startup (≤ 50 × 10 × 128 floats, ~250 KB).
* Bad key or corrupt file → recognition disabled (all faces `UNKNOWN`, enrolment
  returns `disabled`), dashboard alert. The file is **never** silently recreated.
* Limits: `max_people` 50; a person not seen for `expire_days` (180) is deleted by a
  daily sweep; `forget_person` and dashboard delete run `DELETE … ; VACUUM`.
* Names are validated again on the Pi (same rules as `NameCapture`, §8.8) before insert.

**Enrolment** (`enroll_face`): requires the track live or lost ≤ 60 s, ≥ 3 quality
embeddings buffered (if fewer, wait up to 3 s while FaceWatch keeps collecting, then
`low_quality`), gallery not full, enrolment enabled, and no existing person already
matching the track at ≥ `known_min` (prevents duplicates; returns that person as
`merged` instead). Stores up to 5 embeddings with `consent_ts = now`.

---

## 7. Voice gateway (`pico_voice`)

Native Python 3.12 process on the Air, launchd agent, local WebSocket server
`ws://0.0.0.0:8770` (bound to the OrbStack bridge + localhost; bearer `PICO_TOKEN`).

### 7.1 Pipeline

```mermaid
flowchart LR
    MIC["Bose mic (HFP, 16 kHz)"] --> RB["ring buffer 2 s"]
    RB --> WW["openWakeWord<br/>'hey pico' (thr 0.6)"]
    WW -->|wake| VAD["Silero VAD<br/>end after 1.0 s silence, max 15 s"]
    VAD --> STT["whisper.cpp base.en<br/>(Metal)"]
    STT --> SS["StopSpotter<br/>(regex: ^(pico )?stop|halt|freeze)"]
    SS -->|stop| EST["POST pico.local/estop"]
    SS -->|other| WS["WS → brain: Utterance"]
    WSIN["WS ← brain: SpeakRequest"] --> TTS["Piper en_US-lessac-medium"]
    TTS --> SPK["Bose speaker"]
    WW -. "barge-in during SPEAKING" .-> TTS
```

* "Hey Pico" needs a custom openWakeWord model (trained from synthetic speech with the
  openWakeWord training notebook; Phase 2 task). Until then `hey_jarvis` is used.
* Device selection: prefer the input/output device whose name matches the active
  profile (`voice.profile`): `personal` → "Bose"; `show` → speakerphone, then the
  MacBook mic/speakers. Fall back to the MacBook mic/speakers; re-scan every 5 s for
  hot-plug. The profile can be switched from the dashboard without a restart.
* **Show profile** (open speaker, many voices): half-duplex (the mic is ignored while
  SPEAKING plus 300 ms tail, so Pico does not hear itself), barge-in only by hotkey
  unless `aec: true` (speakerphone with hardware echo cancellation), and a noise
  filter on follow-up utterances: dropped (window re-opened, nothing sent) when
  `stt_confidence < 0.5` or fewer than 2 words, **unless** the last `SpeakRequest` had
  `expect="short"` (name or yes/no answers).
* The follow-up window length comes from `SpeakRequest.follow_up_s` (default 10 s;
  the greeter uses 20 s in conversation mode).
* Also listens for `resume` ("pico resume") → `POST /resume` with the HUMAN token, and
  a global hotkey (⌥⌘P) as push-to-talk fallback.

### 7.2 Turn-taking state machine

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> LISTENING: wake word / hotkey
    LISTENING --> IDLE: no speech in 4 s
    LISTENING --> TRANSCRIBING: VAD end
    TRANSCRIBING --> WAITING: Utterance sent
    TRANSCRIBING --> IDLE: STOP spotted (estop sent, say "stopped")
    WAITING --> SPEAKING: SpeakRequest
    WAITING --> IDLE: 20 s timeout (say "sorry, my brain is slow")
    SPEAKING --> LISTENING: barge-in (wake word)
    SPEAKING --> FOLLOW_UP: done & open_follow_up
    SPEAKING --> IDLE: done & !open_follow_up
    FOLLOW_UP --> TRANSCRIBING: speech (VAD) within follow_up_s
    FOLLOW_UP --> IDLE: follow_up_s silence
    TRANSCRIBING --> FOLLOW_UP: show-profile noise filter drops it
```

### 7.3 WebSocket protocol (gateway ⇄ brain)

```json
{"type":"utterance","payload":{...Utterance}}
{"type":"speak","payload":{...SpeakRequest}}
{"type":"speak_done","payload":{"id":"…","interrupted":false}}
{"type":"state","payload":{"state":"SPEAKING"}}
{"type":"ping"} / {"type":"pong"}
```

---

## 8. Brain: ADK agents (`pico_agents`)

### 8.1 Process wiring

```python
# app.py (sketch)
body = McpToolset(connection_params=StreamableHTTPConnectionParams(
    url=cfg.body.url + "/mcp", headers={"Authorization": f"Bearer {token}"}),
    tool_filter=ALLOWED_BODY_TOOLS)         # resume is not in the server anyway
memory = McpToolset(connection_params=StreamableHTTPConnectionParams(url=cfg.memory_url))
info   = McpToolset(connection_params=StreamableHTTPConnectionParams(url=cfg.info_url))

model = RoutedLlm(cfg.models)               # §10
guards = GuardSet(cfg.safety, cfg.budgets)  # §9

root = build_supervisor(model, guards, body, memory, info)   # §8.3
runner = Runner(agent=root, app_name="pico", session_service=InMemorySessionService())

# Event loop: VoiceClient (WS) + BodyEvents (WS) feed InputBus → TurnHandler
```

`TurnHandler.handle(input)`:
1. `PreRouter.route(input)` (deterministic) → `DirectIntent | AgentTurn`.
2. Direct intents run Python handlers (no LLM).
3. `AgentTurn` → `runner.run_async(...)` with `state` = session state; streams ADK events
   to the dashboard trace; final text → `SpeakRequest`.
4. Iteration cap: a counter in session state incremented by `before_model_callback`;
   > 12 → raise `BudgetExceeded` → safe idle + "Sorry, I got muddled, let's try again."

### 8.2 Pre-router (deterministic)

| Pattern (normalised transcript / event) | Intent | Handler |
|---|---|---|
| `stop|halt|freeze` (any position, ≤ 4 words) | STOP | `body.estop` (voice gateway already did; idempotent) |
| `good ?night` | SHUTDOWN | confirm "Shut down now?" → yes → `prepare_shutdown` |
| `resume` | RESUME | voice gateway handles (HUMAN token); brain says "only you can do that from the dashboard or button" if it ever arrives here |
| `good morning|brief me|morning brief` | MORNING (explicit) | `MorningTrigger.explicit()` |
| `face_detected{FaceSeen}` | MORNING (auto) or GREET | `IdentityRouter.on_face(seen, now)` (below) |
| `face_lost{FaceLost}` | — | `GreeterController.on_face_lost` |
| `^log (today'?s )?session[: ]` | LOG | `memory.log_session(text_after_prefix)` → "Logged." |
| any utterance while `greeter.pending == "name"` | NAME_REPLY | `GreeterController.on_name_reply` (§8.8) |
| `yes|yeah|sure|go ahead|ok(ay)?` while `greeter.pending == "consent"` | CONSENT_YES | issue `ConsentGrant(track, name)` |
| `no|nope|don'?t|rather not` while `greeter.pending == "consent"` | CONSENT_NO | greeter: "No problem, I won't remember." |
| `(it'?s|i'?m|my name is) <name>` while `greeter.pending == "consent"` | NAME_REPLY | name correction; re-ask consent |
| `(pico )?forget (me|my face)` | FORGET | only if current primary track is KNOWN: ask "Forget your face and name, <name>?" (pending `forget`) |
| `yes…` / `no…` while `greeter.pending == "forget"` | FORGET_YES / FORGET_NO | yes → `ForgetGrant` → `forget_person` → "Done, I've forgotten you." |
| `bye|goodbye|see you|that'?s all|thanks,? bye` (≤ 5 words) while greeter in CONVERSE | FAREWELL | `GreeterController.farewell()` |
| `yes|yeah|sure|go ahead|ok(ay)?` while a confirmation is pending | CONFIRM_YES | issue `ConfirmGrant` |
| `no|cancel|never ?mind` while pending | CONFIRM_NO | cancel pending |
| anything else | AGENT | supervisor (in greeter CONVERSE: supervisor with `chat_agent` preferred, §8.8) |

Pending replies are matched before the general rows; only one `pending` (confirm,
name, consent or forget) can exist at a time.

`MorningTrigger.auto(now)` returns start iff: `07:00 ≤ now.local < 10:00`
(America/Toronto) ∧ `brief_history.last_date ≠ today` ∧ body `READY` ∧ no active
session. `explicit()` ignores the window and the once-per-day rule.

`IdentityRouter.on_face(seen, now)` (deterministic):

1. If `seen.track_id` is not the primary track, or a non-greeter skill is active
   (find, brief) → ignore (the greeter is told later if the face is still there).
2. If an owner is enrolled: `seen.match == KNOWN ∧ seen.role == OWNER ∧
   MorningTrigger.auto(now)` → MORNING (the brief's greeting uses the name).
   If no owner is enrolled yet: `MorningTrigger.auto(now)` → MORNING (legacy behaviour).
3. Else if `greeter.enabled` → `GreeterController.on_face(seen)`.
4. Else → nothing.

### 8.3 Agent tree

```python
supervisor = LlmAgent(
    name="pico_supervisor", model=model,
    instruction=load_prompts("persona", "supervisor"),
    sub_agents=[morning_brief, find_object, memory_agent, chat_agent],
    tools=[],                                   # routes only
    before_model_callback=guards.before_model,
    after_model_callback=guards.after_model,
)

morning_brief = SequentialAgent(name="morning_brief", sub_agents=[
    ParallelAgent(name="context_gather", sub_agents=[
        HealthFetcher(body),          # custom BaseAgent → state["brief.health"]
        NewsFetcher(info),            # → state["brief.headlines"]
        WeatherFetcher(info),         # → state["brief.weather"]
        ProjectRecap(memory),         # → state["brief.sessions"], ["brief.next_steps"]
    ]),
    LlmAgent(name="brief_writer", model=model, output_key="brief.draft",
             instruction=load_prompts("persona", "brief_writer"),
             output_schema=BriefScript, **guards.callbacks()),
    ScriptValidator(),                # deterministic; template fallback
    Speaker(voice),                   # SpeakRequest(open_follow_up=True); record brief_history
])

find_object = FindController(        # custom BaseAgent, §8.5
    target_parser=LlmAgent(name="target_parser", output_schema=TargetDescriptor, ...),
    scene_judge=LlmAgent(name="scene_judge", output_schema=SceneVerdict, ...),   # list[Detection]
    strategist=LlmAgent(name="search_strategist", output_schema=SearchAction, ...),
    reporter=LlmAgent(name="find_reporter", ...),
    body=body, guards=guards, budgets=cfg.find)

memory_agent = LlmAgent(name="memory_agent", tools=[memory], ...)
chat_agent   = LlmAgent(name="chat_agent",
                        instruction=load_prompts("persona", "self_facts", "chat"),   # + person/history context
                        tools=[info.search, info.read_headline, body.get_status], ...)

greeter = GreeterController(         # custom BaseAgent, §8.8 — NOT a supervisor sub-agent:
    templates=load_yaml("greetings.yaml"),   # started only by IdentityRouter / PreRouter
    self_facts=load_prompts("self_facts"),
    name_extractor=LlmAgent(name="name_extractor", output_schema=NameCapture, ...),
    chat=chat_agent, supervisor=supervisor,
    body=body, voice=voice, guards=guards, cfg=cfg.greeter)
```

Fetchers each have a 5 s timeout; on failure they write `None` and append to
`brief.missing`. If **all** remote sections fail, the writer is skipped and the
template brief is used.

### 8.4 Morning brief details

* `brief_writer` prompt contract: ≤ 230 words, plain sentences, no markdown/URLs/emoji,
  order = greeting → health (one sentence, only problems detailed) → weather → 3–4
  headlines (one sentence each, numbered verbally "first… second…") → last session →
  1–3 next steps → "Want me to find anything or tell you more?".
* `ScriptValidator`: strips `*_#\`[]()<>` and URLs, collapses whitespace, removes emoji
  (Unicode category So), truncates at the last sentence boundary ≤ 230 words, rejects
  if < 40 words → template. Template = deterministic f-string from `BriefContext`.
* After speaking: `brief_history.insert(date, trigger)`, follow-up window opens. The
  last headlines are kept in session state so "tell me more about the second story"
  resolves to `info.read_headline(index=1)`.

### 8.5 Find controller (deterministic state machine)

```mermaid
stateDiagram-v2
    [*] --> PARSE
    PARSE --> CONFIRM: TargetDescriptor valid
    PARSE --> ABORTED: invalid twice
    CONFIRM --> SCAN: ConfirmGrant + EgressGrant issued, lease opened
    CONFIRM --> ABORTED: "no" / 10 s silence
    CONFIRM --> ABORTED: no vision-capable model (offline)
    SCAN --> APPROACH: best detection conf ≥ 0.60
    SCAN --> DECIDE: no candidate
    DECIDE --> MOVE: SearchAction passes MotionGuard
    DECIDE --> DECIDE: guard rejects (≤ 2 re-asks, then fallback action)
    DECIDE --> NOT_FOUND: give_up
    MOVE --> SCAN: MotionResult completed/clamped
    MOVE --> DECIDE: refused (obstacle) — observation recorded
    APPROACH --> VERIFY: approached (or already < 40 cm)
    VERIFY --> FOUND: ≥ 2 of 3 looks present ∧ conf ≥ 0.75 ∧ bbox consistent
    VERIFY --> DECIDE: verification failed (candidate blacklisted by bearing)
    FOUND --> [*]: report + cue found
    NOT_FOUND --> [*]: report
    ABORTED --> [*]: report
    note right of SCAN
      Every state: budget check (180 s, 15 moves, 40 model calls),
      ESTOP / battery_low / user STOP / lease loss → ABORTED.
      Any model/guard failure twice in a row → ABORTED (fail closed).
    end note
```

| Phase | Deterministic work | LLM work |
|---|---|---|
| PARSE | — | `target_parser(utterance)` → `TargetDescriptor` |
| CONFIRM | speak "I'll look for your red mug for up to 3 minutes and drive around — okay?"; wait for pre-router CONFIRM_YES; issue grants; open lease + renewal task | — |
| SCAN | `scan(pan=[-60,-30,0,30,60], tilt=cfg)` → 5 frames | `scene_judge(target, frames)` → 5 × `Detection` (one multi-image call) |
| DECIDE | build `Observation` (last 4 scans' summaries, distance, moves used, refused moves, blacklisted bearings); validate | `search_strategist(observation)` → `SearchAction` |
| MOVE | MotionGuard → body tool (`advance`/`reverse`/`turn`/`look`) | — |
| APPROACH | bearing = pan + (bbox_cx − 0.5) × HFOV(62°); `approach_bearing(bearing, min(30, dist−25))` | — |
| VERIFY | 3 looks: pan −8°, 0°, +8° at current spot; vote | `scene_judge` per look |
| REPORT | `FindOutcome`; save photo locally (7 days); dashboard card; `play_cue("found")` | `find_reporter(outcome)` → ≤ 2 sentences |

Fallback action when the strategist fails twice: `turn_right 90` if `distance ≥ 60`
else `reverse 20` (deterministic, still guarded).

### 8.6 Session state keys

| Key | Writer | Reader |
|---|---|---|
| `session.id`, `session.skill` | TurnHandler | guards |
| `confirm.pending`, `confirm.grant` | FindController / PreRouter | MotionGuard |
| `egress.grant` | FindController | EgressFilter |
| `budget.model_calls`, `budget.moves`, `budget.started_at` | guards | FindController, guards |
| `motion.lease_id` | FindController | MotionGuard, tools |
| `brief.*` | morning agents | writer, validator, chat |
| `find.*` (target, phase, observations, blacklist) | FindController | strategist prompt builder |
| `greeter.phase`, `greeter.track_id`, `greeter.match` | GreeterController | IdentityRouter, PreRouter |
| `greeter.pending` (`name`/`consent`/`forget`/None), `greeter.pending_name`, `greeter.name_attempts` | GreeterController / PreRouter | PreRouter, IdentityGuard |
| `consent.grant`, `forget.grant` | PreRouter | IdentityGuard |
| `person.name`, `person.times_seen`, `person.last_seen` (no ids) | GreeterController | chat_agent prompt builder |
| `conversation.history` (last 6 turns, text) | TurnHandler | chat_agent |
| `greeter.cooldown` (`person_id`/`track_id` → last greeted) | GreeterController | GreeterController |

### 8.7 Prompts (modular files in `brain/agents/prompts/`)

| File | Used by | Output |
|---|---|---|
| `persona.md` | prepended to every user-facing agent | — (Pico: friendly, lightly playful, ≤ 3 sentences unless briefing, plain speech) |
| `supervisor.md` | supervisor | transfer to one sub-agent |
| `brief_writer.md` | brief_writer | `BriefScript` JSON |
| `target_parser.md` | target_parser | `TargetDescriptor` JSON |
| `scene_judge.md` | scene_judge | `SceneVerdict` JSON (list of `Detection`) — instructs "say present=false when unsure" |
| `search_strategist.md` | strategist | `SearchAction` JSON from the allowed enum only |
| `find_reporter.md` | reporter | ≤ 2 spoken sentences |
| `memory.md`, `chat.md` | memory/chat agents | spoken text; `chat.md` adds: answer the person's question in ≤ 3 sentences, use their name at most once, never claim to remember things beyond name and "we've met N times", say "I don't know" rather than invent, offer skills from `self_facts` when asked what Pico can do |
| `self_facts.md` | chat_agent, greeter intro template | — (facts, not instructions: Pico's name, who built it, hardware, skills, limits, privacy promise "I only remember faces if you say so, and only on my own little computer") |
| `name_extractor.md` | name_extractor (fallback only) | `NameCapture` JSON `{name: str | null}` — "return null if no personal name is clearly given" |

Prompts are data: loaded at start, hashed, hash logged with every model call; covered
by `adk eval` sets in `tests/evals/`.

### 8.8 Greeter controller (deterministic state machine)

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> GREET: on_face (primary, enabled, READY, no other skill, not in cooldown)
    GREET --> CONVERSE: KNOWN → named greeting
    GREET --> ASK_NAME: UNCERTAIN → "Hi! Have we met? Remind me your name?"
    GREET --> INTRODUCE: UNKNOWN
    INTRODUCE --> ASK_NAME: intro + "What's your name?"
    ASK_NAME --> CONVERSE: confirm_identity → merged ("Of course, Sam!")
    ASK_NAME --> CONSENT: valid new name ∧ quality_ok ∧ enrol enabled
    ASK_NAME --> CONVERSE: valid name but no quality / enrol disabled (use name this session only)
    ASK_NAME --> ASK_NAME: no name (1 re-ask)
    ASK_NAME --> CONVERSE: 2nd miss / question instead (answered, guest)
    CONSENT --> ENROLL: CONSENT_YES → ConsentGrant
    CONSENT --> CONSENT: name correction
    CONSENT --> CONVERSE: CONSENT_NO / 10 s silence
    ENROLL --> CONVERSE: enrolled / merged / failed (spoken outcome)
    CONVERSE --> CONVERSE: utterance → chat_agent or supervisor
    CONVERSE --> FAREWELL: "bye" / no face ∧ no speech 30 s
    FAREWELL --> IDLE: "Bye, Sam!" + cooldown
    note right of CONVERSE
      Any state: ESTOP / shutdown → IDLE (silent).
      Find or brief requested → greeter SUSPENDED, resumes in
      CONVERSE afterwards if the face is still there.
      Iteration cap and budgets as for every turn.
    end note
```

| Phase | Deterministic work | LLM work |
|---|---|---|
| GREET | look at face (FaceWatch already centring), pick template by `match` and `times_seen`/`last_seen` | — |
| INTRODUCE | speak `intro` template filled from `self_facts` (≤ 3 sentences) ending in "What's your name?" with `expect="short"` | — |
| ASK_NAME | `NameCapture`: regex `(?:i'?m|my name is|it'?s|call me|this is)\s+(\w[\w' -]{0,29})` or a bare 1–2-word reply; validator; if regex fails and the reply is ≤ 8 words → LLM | `name_extractor` (fallback only) |
| CONSENT | speak "Nice to meet you, Sam! Can I remember your face so I can say hi next time?" (`expect="short"`, follow-up 10 s) | — |
| ENROLL | IdentityGuard → `enroll_face(track, name, utterance_id)`; speak outcome template | — |
| CONVERSE | set `person.*`; every `SpeakRequest` uses `follow_up_s=20` while a face is in view; route utterance: skill keywords / supervisor decision → supervisor, otherwise `chat_agent` | `chat_agent` |
| FAREWELL | speak farewell template; `cooldown[person or track] = now` | — |

**Name validator** (deterministic, also enforced on the Pi): 1–3 tokens, each
`^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'-]{0,19}$`, total ≤ 30 chars, not in a stop-list
(`yes, no, hi, hello, pico, robot, okay, what, nothing, …`), title-cased for speech.
The extractor's output goes through the same validator; invalid → treated as no name.

**Templates** (`config/greetings.yaml`, randomised without immediate repeats):

```yaml
known_recent:   ["Hey {name}, welcome back!", "Hi again, {name}!"]          # last_seen < 1 day
known:          ["Hi {name}! Good to see you again.", "{name}! It's been a while."]
uncertain:      ["Hi there! I think we've met. Can you remind me your name?"]
unknown_hello:  ["Hi! I'm Pico."]
intro:          ["I'm a little robot car built by {owner_name}. I can see, chat, and find lost things. What's your name?"]
consent:        ["Nice to meet you, {name}! Can I remember your face so I can say hi next time?"]
consent_no:     ["No problem, I won't remember. Ask me anything!"]
enrolled:       ["Got it, {name}! Now, what would you like to know?"]
merged:         ["Of course, {name}! Good to see you again."]
enroll_failed:  ["Hmm, I couldn't get a good look, but it's lovely to meet you, {name}."]
no_name:        ["That's okay! Ask me anything."]
farewell:       ["Bye {name}!", "See you later, {name}!"]
farewell_anon:  ["Bye! Come say hi again."]
```

**Cooldown and multiple faces.** A person (or anonymous track) is not re-greeted for
`regreet_cooldown_min` (10). If the primary track changes during CONVERSE to a
different known person, Pico greets them briefly ("Oh, hi Priya!") and continues; a
different unknown person is greeted after the current answer finishes (at most one
queued greeting). `other_faces > 0` never triggers enrolment for anyone but the
primary track.

**Budgets.** No LLM calls in GREET / INTRODUCE / CONSENT / ENROLL / FAREWELL; at most
1 `name_extractor` call per reply; CONVERSE turns use the normal 12-call cap. Target:
stable face → first word < 2.5 s (templates + Piper only).

---

## 9. Guards (`pico_guards`)

### 9.1 MotionGuard (`before_tool_callback` for body tools)

Rejects (returns an error dict to the agent, records a guard event, increments the
failure counter) unless **all** hold:

1. Tool ∈ allowlist for the active skill (`find_object`: advance, reverse, turn,
   approach_bearing, look, scan, snapshot, play_cue, estop; `morning_brief`: get_status,
   play_cue; `greeter` (GreeterController only, never an LlmAgent): look, wiggle_hello,
   play_cue, get_status, confirm_identity, enroll_face, forget_person; others:
   get_status only). `list_people` is dashboard-only. No LLM agent has any identity
   tool.
2. Args validate against the contract model **and** config bounds (stricter than
   schema: e.g. `advance ≤ 60`, `reverse ≤ 25`).
3. For wheel motion: `confirm.grant` valid and unexpired; `motion.lease_id` present and
   matches; last `RobotStatus.safety_state == READY`; battery not low.
4. Budget: `moves < 15`, elapsed < 180 s.
5. For `advance`: `distance_cm ≤ last_distance_cm − stop_distance_cm − 5` (avoid
   asking the daemon for something it will refuse).

### 9.2 EgressFilter (`before_model_callback`)

```text
for each part in llm_request.contents:
    if part is inline image:
        require session.skill == "find_object"
        require egress.grant valid, unexpired, session matches
        require frame metadata purpose ∈ grant.purposes and faces_blurred == True
        require routed model is a cloud model with vision capability
        else → raise EgressDenied (step aborted, nothing sent)
    if part is audio: always raise EgressDenied
text: allowed (transcripts, context); secrets scrubber removes tokens/keys by regex
```

Grant lifetime = find budget + 30 s; revoked on FOUND/NOT_FOUND/ABORTED.

### 9.3 OutputValidator (`after_model_callback`)

Parses structured outputs into their contract model; on failure: one repair retry with
the validation error appended; second failure → `InvalidModelOutput` → caller's safe
path. Free-text outputs are passed to the speech sanitiser (same rules as
ScriptValidator, max 3 sentences for non-brief agents).

### 9.4 Budgets

| Budget | Limit | Scope |
|---|---|---|
| model calls | 12 / turn, 40 / find session | session state |
| find duration | 180 s | FindController clock |
| moves | 15 / find session | FindController |
| guard rejections | 2 consecutive → fallback; 4 total → ABORTED | FindController |
| speak length | 230 words brief, 3 sentences otherwise | validators |
| name extraction | 1 LLM call per reply, 2 name attempts per greeting | GreeterController |
| enrolment | 1 per track; ≤ 50 people | IdentityGuard, gallery |

### 9.5 IdentityGuard (`before_tool_callback` for identity tools)

Decision table (every row must hold, otherwise the call is rejected, nothing is sent
to the Pi, a guard event is logged, and the greeter speaks its "failed" template):

| Tool | Required |
|---|---|
| `enroll_face(track_id, name, utterance_id)` | caller is GreeterController in phase ENROLL; `consent.grant` present, unexpired (30 s), same session; `grant.track_id == track_id`; `grant.name == name`; `grant.utterance_id == utterance_id`; `name` passes the validator; `greeter.enroll_guests` true; track is still the primary (or lost ≤ 60 s) |
| `confirm_identity(track_id, name)` | caller is GreeterController in ASK_NAME; last `FaceSeen.match == UNCERTAIN` for that track; name passes the validator |
| `forget_person(person_id)` | `forget.grant` present, unexpired, same session, `grant.person_id == person_id == ` current KNOWN primary person |

Grants are single-use and revoked on use, on `face_lost` of their track, on E-STOP,
and at session end. Recognition results never appear in MotionGuard or EgressFilter
inputs (P8).

---

## 10. Model router (`pico_models`)

`RoutedLlm(BaseLlm)` wraps an ordered list of backends:

| Order | Backend | ADK class | Capabilities | Config key |
|---|---|---|---|---|
| 1 | Gemini Flash (paid) | native `Gemini` | text, vision, tools, JSON | `models.primary` |
| 2 | NIM Nemotron (optional) | `LiteLlm("nvidia_nim/…")` | text, tools, JSON | `models.fallback` |
| 3 | Ollama `llama3.2:3b` | `LiteLlm("ollama_chat/llama3.2:3b")` | text, JSON (weak tools) | `models.offline` |

* Circuit breaker per backend: open after 2 consecutive failures or 8 s timeout; half-
  open after 60 s.
* Request requiring vision → only vision-capable backends; none available →
  `NoCapableModel` → FindController ABORTED with "my seeing-cloud is offline".
* Offline mode publishes `brain_mode=degraded` to the dashboard and the brief writer
  uses the short template + 3B model polish.
* Model IDs live in `config/pico.yaml`, never in code.

---

## 11. Memory MCP

SQLite at `/data/pico.db` (PVC) + `/data/project_log.md` (append-only, human readable).

```sql
CREATE TABLE log_entries (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, text TEXT NOT NULL, tags TEXT DEFAULT '[]');
CREATE VIRTUAL TABLE log_vec USING vec0(id INTEGER PRIMARY KEY, embedding FLOAT[768]);  -- sqlite-vec
CREATE TABLE next_steps (id INTEGER PRIMARY KEY, ts TEXT, text TEXT, done INTEGER DEFAULT 0);
CREATE TABLE brief_history (date TEXT PRIMARY KEY, delivered_at TEXT, trigger TEXT);
CREATE TABLE find_history (id TEXT PRIMARY KEY, ts TEXT, target TEXT, outcome TEXT, reason TEXT,
                           location_hint TEXT, photo_path TEXT, moves INTEGER, elapsed_s REAL);
CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT);
```

| Tool | Purpose |
|---|---|
| `log_session(text, tags?)` | insert + embed (Ollama `nomic-embed-text` on `host.orb.internal:11434`) + append markdown |
| `recent_sessions(n=3)` | for brief |
| `search_log(query, k=5)` | semantic search (vec) with keyword fallback |
| `add_next_step(text)`, `list_next_steps()`, `complete_next_step(id)` | roadmap |
| `record_brief(date, trigger)`, `last_brief_date()` | once-per-day rule |
| `record_find(outcome)` | history |

Embedding failure → entry stored without vector (keyword search still works).

---

## 12. Info MCP

| Tool | Source | Notes |
|---|---|---|
| `headlines(topics, n=4)` | RSS via `feedparser` from `config/feeds.yaml` (Google News Technology & Robotics topic feeds, CBC Toronto, Hacker News front page, IEEE Spectrum Robotics) | de-dup by normalised title, newest first, ≤ 24 h old; 10 min cache |
| `read_headline(index)` | fetches article page, extracts main text (`trafilatura`), ≤ 1500 chars | for "tell me more" |
| `weather(location="Brampton")` | Open-Meteo forecast API (lat 43.73, lon −79.76) | 30 min cache |
| `search(query, n=5)` | SearXNG `/search?format=json` (in-cluster) → fallback `ddgs` | snippets only |

All HTTP: 5 s timeout, 1 retry, user-agent `pico-robot/1.0`.

---

## 13. Dashboard

FastAPI + static HTML/JS (no build step), `http://localhost:8080` on the Air.

| View / API | Content |
|---|---|
| Live | MJPEG proxy from body, battery, safety state, distance, brain mode (normal/degraded) |
| STOP (big red, always visible) | `POST /api/estop` → backend → `POST pico.local/estop` directly (target < 300 ms) |
| Resume (with confirm dialog) | `POST /api/resume` → body `/resume` with HUMAN token |
| Conversation | utterances + Pico replies (SSE from brain) |
| Agent trace | ADK events: agent, tool calls, guard decisions, model backend, latency |
| Find | current phase, scan thumbnails (local only), found photo cards |
| Memory | project log, next steps |
| People | `GET /people` via the body (HUMAN token): name, role, first/last seen, times seen; rename, delete, **mark as owner** (one owner); greeter on/off, enrol-guests on/off, voice profile personal/show. No face images are shown (none are stored) |

The dashboard has no LLM and no ability to move the robot except STOP/Resume.

---

## 14. Sequence diagrams

### S1 — Boot and readiness

```mermaid
sequenceDiagram
    autonumber
    participant SD as pico-safety
    participant B as body pod
    participant BR as brain
    participant V as pico-voice
    participant U as You
    Note over SD: systemd: ExecStartPre zero motors
    SD->>SD: init HAL, state LOCKED
    B->>SD: hello{v1.0}
    SD-->>B: ok, LOCKED
    loop every 250 ms
        B->>SD: heartbeat
    end
    SD-->>B: READY
    B->>B: /readyz true (camera ok)
    BR->>B: MCP initialize + WS subscribe (backoff 1,2,4..30 s)
    B-->>BR: event robot_ready
    BR->>V: connect WS
    BR->>B: play_cue("awake")
    alt greeter enabled
        Note over B,BR: FaceWatch starts. A face → S11 / S12, none → idle look-around
    else greeter disabled
        BR->>V: speak("Pico is awake.")
        V->>U: audio
    end
```

### S2 — Morning brief (face trigger)

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant FW as face-watch (Pi)
    participant SD as pico-safety
    participant BR as brain (TurnHandler)
    participant MB as morning_brief
    participant MEM as memory-mcp
    participant INFO as info-mcp
    participant G as Gemini
    participant V as pico-voice
    U->>FW: sits at desk (07:42)
    FW->>FW: face in 4/5 frames
    FW->>SD: pan_tilt (centre face, 10 Hz)
    FW->>SD: steer ±15° x2 (wiggle)
    FW->>BR: event face_detected
    BR->>BR: IdentityRouter: owner (or no owner enrolled) ∧ MorningTrigger.auto → in window, not done today, READY
    BR->>MB: run
    par context_gather (5 s timeouts)
        MB->>FW: get_status (body MCP)
        MB->>INFO: headlines(n=4)
        MB->>INFO: weather(Brampton)
        MB->>MEM: recent_sessions(3), list_next_steps()
    end
    MB->>G: brief_writer(BriefContext) [text only]
    G-->>MB: BriefScript JSON
    MB->>MB: OutputValidator + ScriptValidator (≤230 words, plain)
    MB->>V: speak(script, open_follow_up)
    V->>U: ~90 s brief
    MB->>MEM: record_brief(today, "face")
    V->>V: FOLLOW_UP window 10 s
```

### S3 — Follow-up into Find (confirm + grants)

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant V as pico-voice
    participant PR as PreRouter
    participant SUP as supervisor
    participant FC as FindController
    participant G as Gemini
    participant B as body
    U->>V: "find my red mug" (in follow-up window)
    V->>PR: Utterance(in_follow_up=true)
    PR->>SUP: AGENT
    SUP->>FC: transfer find_object
    FC->>G: target_parser
    G-->>FC: {name:"mug", attributes:["red"]}
    FC->>V: speak("I'll drive around for up to 3 minutes to look for your red mug. Okay?")
    U->>V: "yes"
    V->>PR: Utterance
    PR->>FC: CONFIRM_YES → ConfirmGrant
    FC->>FC: issue EgressGrant(find_scan, find_verify, ttl 210 s)
    FC->>B: open_motion_lease
    B-->>FC: lease_id
    FC->>FC: start lease renewal task (300 ms)
    FC->>B: play_cue("thinking")
```

### S4 — One search iteration (scan → decide → move)

```mermaid
sequenceDiagram
    autonumber
    participant FC as FindController
    participant B as body
    participant SD as pico-safety
    participant EF as EgressFilter
    participant G as Gemini
    participant MG as MotionGuard
    FC->>B: scan(pan=[-60,-30,0,30,60])
    B->>SD: pan_tilt ×5 (settle 250 ms each)
    B->>B: capture, blur faces, resize 640
    B-->>FC: 5 × Frame(faces_blurred=true)
    FC->>EF: scene_judge request with images
    EF->>EF: grant ok, purpose ok, blurred, cloud vision model
    EF->>G: request
    G-->>FC: 5 × Detection (all present=false)
    FC->>G: search_strategist(Observation)
    G-->>FC: {action:"turn_left", turn_deg:90}
    FC->>MG: validate turn_left 90
    MG-->>FC: ok (grant, lease, READY, moves 3/15)
    FC->>B: turn(left, 90, lease)
    B->>SD: arc segments (each ≤ 2 s, lease checked)
    SD-->>B: MotionResult completed
    B-->>FC: completed
```

### S5 — Candidate, approach, verify, report

```mermaid
sequenceDiagram
    autonumber
    participant FC as FindController
    participant B as body
    participant SD as pico-safety
    participant G as Gemini
    participant V as pico-voice
    participant D as dashboard
    participant U as You
    G-->>FC: Detection(pan 30, conf 0.71, bbox cx 0.62)
    FC->>FC: bearing = 30 + (0.62-0.5)*62 ≈ 37°
    FC->>B: approach_bearing(37, 30 cm, lease)
    B->>SD: arc (distance re-checked, R5)
    SD-->>B: completed
    loop 3 looks (pan -8, 0, +8)
        FC->>B: snapshot(find_verify)
        FC->>G: scene_judge
        G-->>FC: Detection
    end
    FC->>FC: vote 3/3 present, conf ≥ 0.75, bbox consistent → FOUND
    FC->>B: close_motion_lease, play_cue("found")
    FC->>FC: revoke EgressGrant
    FC->>G: find_reporter(FindOutcome) [text only]
    G-->>FC: "Found it! Your red mug is on the floor beside the couch."
    FC->>V: speak
    V->>U: audio
    FC->>D: found card + photo (local)
```

### S6 — STOP paths (no LLM involved)

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant BTN as HAT button
    participant D as dashboard
    participant V as pico-voice
    participant B as body
    participant SD as pico-safety
    participant BR as brain
    alt button
        U->>BTN: press
        BTN->>SD: R11 → ESTOP (< 50 ms)
    else dashboard
        U->>D: click STOP
        D->>B: POST /estop
        B->>SD: estop (< 300 ms total)
    else voice
        U->>V: "Pico stop"
        V->>V: StopSpotter match
        V->>B: POST /estop (< 1.5 s total)
    end
    SD->>SD: motors 0, ESTOP latched
    SD-->>B: event estop
    B-->>BR: event estop
    BR->>BR: abort skill, revoke grants, close lease
    BR->>V: speak("Stopped. Tap resume when you're ready.")
    Note over U,SD: Only the button long-press, dashboard Resume or voice "Pico resume" (HUMAN token) clears it
```

### S7 — Brain loss mid-drive (watchdog)

```mermaid
sequenceDiagram
    autonumber
    participant BR as brain
    participant B as body
    participant SD as pico-safety
    BR->>B: renew lease (t=0)
    B->>SD: lease_renew
    Note over BR: Air lid closed / Wi-Fi drops / pod crash
    SD->>SD: t=1.0 s lease expired → motors 0, MotionResult interrupted(lease_expired)
    SD-->>B: event obstacle/fault none, state READY (no lease)
    B->>B: MCP session dropped, keep serving telemetry
    Note over BR: brain reconnects later → sees READY + find history ABORTED(lease_lost)
```

### S8 — "Pico, good night"

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant V as pico-voice
    participant PR as PreRouter
    participant B as body
    participant SD as pico-safety
    U->>V: "Hey Pico, good night"
    V->>PR: Utterance
    PR->>V: speak("Shut me down for the night?")
    U->>V: "yes"
    PR->>B: prepare_shutdown("user")
    B->>SD: prepare_shutdown
    SD->>SD: SHUTTING_DOWN: motors 0, servos centre
    B->>B: play_cue("goodnight") + speak on robot "Switch me off when the green light stops blinking"
    SD->>SD: after 5 s: systemctl poweroff
    U->>U: flips power switch after LED stops
```

### S9 — Offline / degraded

```mermaid
sequenceDiagram
    autonumber
    participant BR as brain
    participant R as RoutedLlm
    participant G as Gemini
    participant O as Ollama 3B
    participant V as pico-voice
    BR->>R: brief_writer
    R->>G: request
    G--xR: timeout 8 s
    R->>G: retry → fail → breaker OPEN
    R->>O: request (text only)
    O-->>R: short brief
    R-->>BR: BriefScript (degraded)
    BR->>V: speak("My thinking cloud is offline, so here's a short brief…")
    Note over BR: later: "find my keys" → NoCapableModel → "I can't see well without my cloud friend, let's try later."
```

### S10 — Logging a session

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant V as pico-voice
    participant PR as PreRouter
    participant M as memory-mcp
    participant O as Ollama (embed)
    U->>V: "Hey Pico, log today's session: calibrated the pan tilt servos"
    V->>PR: Utterance
    PR->>M: log_session("calibrated the pan tilt servos")
    M->>O: embed
    O-->>M: vector[768]
    M->>M: insert row + vec + append project_log.md
    M-->>PR: id 42
    PR->>V: speak("Logged it.")
```

### S11 — Power on, meet a stranger, remember them (with consent)

```mermaid
sequenceDiagram
    autonumber
    participant U as Guest (Sam)
    participant FW as FaceWatch + FaceRecognizer (Pi)
    participant SD as pico-safety
    participant IR as IdentityRouter
    participant GC as GreeterController
    participant IG as IdentityGuard
    participant V as pico-voice (show profile)
    Note over FW: robot_ready → FaceWatch running
    U->>FW: stands in front of Pico
    FW->>FW: track 7 stable (4/5 frames, primary)
    FW->>SD: pan_tilt centre on face (10 Hz) + steer wiggle
    FW->>FW: 3 quality crops → SFace → best 0.12 → UNKNOWN
    FW->>IR: face_detected{track 7, unknown, quality_ok}
    IR->>GC: on_face (not owner → greeter)
    GC->>V: speak("Hi! I'm Pico. I'm a little robot car built by {owner_name}… What's your name?", expect=short)
    V->>U: audio
    U->>V: "I'm Sam"
    V->>GC: Utterance (pending=name) → NameCapture regex → "Sam" ✓
    GC->>V: speak("Nice to meet you, Sam! Can I remember your face so I can say hi next time?", expect=short)
    U->>V: "sure"
    V->>GC: PreRouter CONSENT_YES → ConsentGrant(track 7, "Sam")
    GC->>IG: enroll_face(7, "Sam", utterance_id)
    IG->>IG: grant valid, same track/name/utterance ✓
    IG->>FW: enroll_face (MCP)
    FW->>FW: 5 embeddings → AES-GCM → gallery.db
    FW-->>GC: EnrollResult(enrolled, PersonSummary Sam)
    GC->>V: speak("Got it, Sam! Now, what would you like to know?", follow_up_s=20)
    Note over U,V: CONVERSE: no wake word needed while Sam is in view
```

### S12 — Returning person, questions, goodbye

```mermaid
sequenceDiagram
    autonumber
    participant U as Sam
    participant FW as FaceWatch + FaceRecognizer (Pi)
    participant GC as GreeterController
    participant CH as chat_agent
    participant G as Gemini
    participant V as pico-voice
    U->>FW: walks up next day
    FW->>FW: track 12 stable → SFace → Sam 0.61, runner-up 0.20 → KNOWN
    FW->>GC: face_detected{known, name "Sam", times_seen 2}
    GC->>V: speak("Hi Sam! Good to see you again.", follow_up_s=20)
    U->>V: "What can you do?"
    V->>GC: Utterance (in_follow_up)
    GC->>CH: question + person{name Sam, met 2×} + history
    CH->>G: persona + self_facts + chat prompt [text only]
    G-->>CH: "I can chat, give a morning brief, and drive around to find lost things."
    CH-->>GC: answer (OutputValidator: ≤ 3 sentences, plain)
    GC->>V: speak(answer, follow_up_s=20)
    U->>V: "How far away is the moon?"
    GC->>CH: question
    CH->>G: + info.search if needed
    GC->>V: speak(answer, follow_up_s=20)
    U->>V: "Okay, bye Pico"
    V->>GC: PreRouter FAREWELL
    GC->>V: speak("See you later, Sam!", open_follow_up=false)
    GC->>GC: cooldown[Sam] = now → IDLE
```

---

## 15. Configuration

### 15.1 `config/safety.yaml` (Pi, `/etc/pico/safety.yaml`)

```yaml
loop_hz: 50
max_speed: 40
max_reverse_speed: 20
max_reverse_cm: 25
max_steer_deg: 30
pan_limits_deg: [-80, 80]
tilt_limits_deg: [-30, 60]
max_move_ms: 2000
stop_distance_cm: 20
slow_distance_cm: 40
ultrasonic_hz: 20
cliff_threshold: 200        # calibrate per floor; below = edge/void
heartbeat_timeout_ms: 1000
lease_ttl_ms: 1000
battery_warn_v: 7.0
battery_shutdown_v: 6.6
battery_sustain_s: 10
calibration:
  steer_offset_deg: 0
  pan_offset_deg: 0
  tilt_offset_deg: 0
  cm_per_s_at_speed_30: 25.0
```

### 15.1a `config/face_id.yaml` (Pi, body ConfigMap — thresholds live on the Pi with the gallery)

```yaml
model: /opt/pico/models/face_recognition_sface_2021dec.onnx
detector_stable: {frames: 5, hits: 4, min_score: 0.8}
track: {iou_min: 0.3, lost_after_s: 3, buffer_embeddings: 8, buffer_ttl_after_lost_s: 60}
quality: {min_score: 0.90, min_face_px: 80, max_frontal_offset: 0.35, min_sharpness: 60}
match: {crops: 3, collect_s: 3, known_min: 0.45, known_margin: 0.05, uncertain_min: 0.30, adapt_min: 0.55}
gallery: {path: /var/lib/pico/faces/gallery.db, max_people: 50, max_embeddings_per_person: 10,
          enroll_embeddings: 5, expire_days: 180}
```

### 15.2 `config/pico.yaml` (Air, Helm ConfigMap)

```yaml
timezone: America/Toronto
location: {name: Brampton, lat: 43.73, lon: -79.76}
morning: {window: ["07:00", "10:00"], once_per_day: true}
face_watch_window: ["06:30", "10:30"]   # used only when greeter.enabled is false
body: {url: "https://pico.local:8443", ca_file: /etc/pico/ca.pem}
voice:
  url: "ws://host.orb.internal:8770"
  profile: show                          # personal | show (switchable from the dashboard)
  profiles:
    personal: {device: "Bose", half_duplex: false, barge_in: wake_word}
    show:     {device: "Speak|PowerConf|MacBook", half_duplex: true, aec: false, barge_in: hotkey,
               min_words_follow_up: 2, min_stt_confidence: 0.5}
greeter:
  enabled: true
  enroll_guests: true                    # false: greet + chat, never remember new faces
  owner_name: "<your name>"              # used in the intro template
  regreet_cooldown_min: 10
  conversation_follow_up_s: 20
  conversation_end_no_face_s: 30
  consent_ttl_s: 30
  max_name_attempts: 2
  idle_look_around: {enabled: true, every_s: 20, pan_deg: [-60, 60], tilt_deg: 10}
models:
  primary:  {provider: gemini, model: "gemini-flash-latest", vision: true, timeout_s: 8}
  fallback: {provider: nim, model: "nvidia_nim/<nemotron-model-id>", vision: false, enabled: false}
  offline:  {provider: ollama, model: "ollama_chat/llama3.2:3b", base_url: "http://host.orb.internal:11434", vision: false}
budgets: {model_calls_per_turn: 12}
find:
  max_seconds: 180
  max_moves: 15
  max_model_calls: 40
  scan_pan_deg: [-60, -30, 0, 30, 60]
  candidate_conf: 0.60
  verify_conf: 0.75
  verify_votes: 2
  verify_looks: 3
  hfov_deg: 62
  photo_retention_days: 7
brief: {max_words: 230, headlines: 4}
```

### 15.3 Secrets

| Secret | Where | Created by |
|---|---|---|
| `GEMINI_API_KEY` | k8s Secret `pico-brain/model-keys` | `create-secrets.sh` on the Air |
| `NVIDIA_API_KEY` (optional) | same | same |
| `PICO_TOKEN` | k8s Secret on Pi + Air; launchd env (Keychain) for voice | `create-secrets.sh` |
| `PICO_HUMAN_TOKEN` | Pi `/etc/pico/human_token` (daemon), Secret for dashboard, Keychain for voice — **not** mounted in brain pod | same |
| TLS CA + `pico.local` cert | Pi Secret `body-tls`; CA ConfigMap on Air | `make-ca.sh` |
| `FACE_GALLERY_KEY` (32 bytes) | Pi Secret `face-key`, mounted only into the body pod; offline backup copy kept by you (losing it = gallery unreadable) | `create-secrets.sh` on the Pi |

Never committed; `.gitignore` + `gitleaks` in CI; never on the office Mac.

---

## 16. Deployment artifacts

### 16.1 Images (all `linux/arm64`, GHCR `ghcr.io/<you>/pico-*`)

| Image | Base | Notes |
|---|---|---|
| `pico-body` | `debian:bookworm-slim` + Raspberry Pi apt repo | `python3-picamera2`, `libcamera`, `python3-opencv` (≥ 4.8 for `FaceRecognizerSF`/`FaceDetectorYN`); YuNet + SFace ONNX files baked in at `/opt/pico/models` (pinned SHA-256); `cryptography` for AES-GCM; system Python 3.11 venv with `--system-site-packages`; non-root user in `video,audio` groups where possible |
| `pico-brain` | `python:3.12-slim` | multi-stage `uv sync --frozen`; ADK, mcp, litellm |
| `pico-dashboard` | `python:3.12-slim` | |
| `pico-memory-mcp` | `python:3.12-slim` | sqlite-vec |
| `pico-info-mcp` | `python:3.12-slim` | feedparser, trafilatura, ddgs |
| `searxng` | upstream `searxng/searxng` | pinned digest |

### 16.2 Helm charts

```text
deploy/helm/pico-edge/
  Chart.yaml  values.yaml
  templates/{deployment-body.yaml, configmap.yaml, secret-refs.yaml, _helpers.tpl, NOTES.txt}
deploy/helm/pico-brain/
  Chart.yaml  values.yaml
  templates/{deployment-brain.yaml, deployment-dashboard.yaml, deployment-memory.yaml,
             deployment-info.yaml, deployment-searxng.yaml, services.yaml, pvc-memory.yaml,
             configmap-pico.yaml, configmap-prompts.yaml, networkpolicy.yaml, _helpers.tpl}
```

`pico-edge` body Deployment essentials:

```yaml
spec:
  replicas: 1
  strategy: {type: Recreate}           # camera can only be opened once
  template:
    spec:
      hostNetwork: true
      dnsPolicy: ClusterFirstWithHostNet
      containers:
        - name: body
          image: ghcr.io/<you>/pico-body:{{ .Values.image.tag }}
          securityContext: {privileged: true}      # camera (/dev/video*, /dev/media*), audio (/dev/snd)
          volumeMounts:
            - {name: safety-sock, mountPath: /run/pico}
            - {name: udev, mountPath: /run/udev, readOnly: true}
            - {name: faces, mountPath: /var/lib/pico/faces}
          env:
            - name: FACE_GALLERY_KEY
              valueFrom: {secretKeyRef: {name: face-key, key: key}}
          readinessProbe: {httpGet: {path: /readyz, port: 8443, scheme: HTTPS}, periodSeconds: 2}
          livenessProbe:  {httpGet: {path: /healthz, port: 8443, scheme: HTTPS}, periodSeconds: 5}
          resources: {requests: {memory: 256Mi, cpu: 250m}, limits: {memory: 768Mi}}
      volumes:
        - {name: safety-sock, hostPath: {path: /run/pico, type: Directory}}
        - {name: udev, hostPath: {path: /run/udev}}
        - {name: faces, hostPath: {path: /var/lib/pico/faces, type: DirectoryOrCreate}}
```

The gallery lives on a hostPath (not a PVC) so `helm uninstall` never deletes it;
`install-pi.sh` creates `/var/lib/pico/faces` with mode 0700. Deleting the gallery is
an explicit act (dashboard, "forget me", or `rm` on the Pi).

`pico-brain`: brain/dashboard/memory/info/searxng Deployments (1 replica each),
ClusterIP services, dashboard `LoadBalancer` (OrbStack maps it to `localhost:8080`),
memory PVC 1 Gi (`local-path`), prompts mounted from ConfigMap (so prompt edits are a
`helm upgrade`, not an image rebuild), NetworkPolicy: only brain may reach memory/info.

### 16.3 Host services

* Pi: `install-pi.sh` → creates user `pico`, venv for `pico_safety`, installs unit,
  `curl -sfL https://get.k3s.io | sh -s - --write-kubeconfig-mode 644
  --disable traefik --disable servicelb --tls-san pico.local` (we don't need ingress;
  `--tls-san` puts `pico.local` in the API server certificate so the Air can use
  `~/.kube/pico.yaml` with `server: https://pico.local:6443`), enables both.
  Prerequisite on Raspberry Pi OS: append `cgroup_memory=1 cgroup_enable=memory` to
  `/boot/firmware/cmdline.txt` and reboot.
* Air: `install-air.sh` → OrbStack (Kubernetes on, start at login, memory limit
  ~3 GB), Ollama (login item, `ollama pull nomic-embed-text llama3.2:3b`),
  `pico-voice` venv + launchd plist (`RunAtLoad`, `KeepAlive`), Energy settings:
  prevent sleep on power adapter.
* Pods reach native Air services (voice gateway :8770, Ollama :11434) via OrbStack's
  host alias **`host.orb.internal`** (`host.docker.internal` also resolves). The name
  lives only in `config/pico.yaml`. Verify on first install with
  `kubectl run t --rm -it --image=busybox -- nslookup host.orb.internal`. Ollama must
  listen beyond loopback for pods to reach it (`OLLAMA_HOST=0.0.0.0:11434` in its
  launch environment), and the voice gateway already binds the OrbStack bridge (§7).

### 16.4 CI/CD

```mermaid
flowchart LR
    DEV["office Mac<br/>(sim mode)"] -->|push / PR| GH["GitHub"]
    GH --> CI["ci.yml: ruff, black --check, mypy --strict,<br/>pytest + coverage ≥ 85%, radon A,<br/>import-linter, gitleaks, contract snapshot,<br/>sim e2e, adk eval (mocked model)"]
    CI -->|tag vX.Y.Z| IMG["images.yml: buildx linux/arm64 → GHCR"]
    IMG --> AIRD["Air: helm upgrade pico-brain"]
    IMG --> PID["Pi: helm upgrade pico-edge"]
    IMG -. "phase 5" .-> ARGO["Argo CD on each cluster watches deploy/"]
```

---

## 17. Simulator (`pico_sim`)

* `World`: 2D room (cm grid) from a YAML scenario: walls, boxes, couch, a "cliff" strip
  (stairs), target objects with positions; robot pose (x, y, θ) with bicycle-model
  kinematics (wheelbase 9.5 cm) and Gaussian noise on motion.
* Sim drivers implement the HAL: ultrasonic = ray-cast with ±1 cm noise and a 30° cone;
  grayscale = floor/cliff map; battery = linear drain; camera = rendered top-down-to-
  first-person view is overkill → instead a **photo bank**: each scenario lists photos
  tagged by viewpoint bearing range, so `frame()` returns the photo for the current
  bearing/pan (real photos of your room taken in Phase 1).
* `pico-sim` runs the real safety daemon + body server against sim drivers (same
  socket, same MCP) — the brain cannot tell the difference.
* **Greeter in sim:** the photo bank has no faces (and must not contain real people's
  faces). Instead a `ScriptedFaceSource` replaces YuNet/SFace output with timed
  `FaceSeen`/`FaceLost` events from the scenario file (e.g. `t=2 s: track 1 unknown;
  t=40 s: lost`), and a fake gallery records `enroll_face`/`forget_person` calls. The
  real matcher and gallery are covered by unit tests with synthetic 128-d vectors at
  controlled cosine similarities. A text "voice" (`pico-sim say "I'm Sam"`) injects
  utterances.
* Office Mac dev: `make sim-up` → docker compose (daemon+body sim) + brain pointing at
  local Ollama `gemma4` (vision-capable) as "primary" via config profile `dev`.

---

## 18. Observability

* Structured JSON logs (`structlog`) with `session_id`, `turn_id`, `skill`, `phase`.
* Every model call logs: agent, backend, prompt hash, tokens, latency, guard verdicts.
  Transcripts at INFO; images never logged (only frame ids).
* Dashboard trace is fed from ADK events + guard events over SSE.
* Metrics (phase 5): Prometheus endpoint per pod (find success rate, time-to-find,
  guard rejections, E-STOP count, model fallback count, brief latency).

---

## 19. Test design

| Level | What | Tools | Gate |
|---|---|---|---|
| Unit | every deterministic module: safety rules/state machine, watchdog, macros, blur fail-closed, pre-router, MorningTrigger, IdentityRouter, FindController + GreeterController transitions, guards (incl. IdentityGuard), validators, NameCapture + name validator, face tracker, quality gate, matcher bands, gallery (encrypt/decrypt, expiry, delete + VACUUM, bad key → disabled), router breaker, memory, feeds parsing | pytest, hypothesis (property tests on rules, names), freezegun | CI, ≥ 85 % |
| Contract | schema snapshots, JSON round-trip, version handshake | pytest | CI |
| Integration | daemon ⇄ body over real socket with sim HAL; brain ⇄ body MCP; brain ⇄ voice WS (fake audio) | pytest-asyncio, docker compose | CI |
| Agent evals | supervisor routing, target parsing, strategist only emits legal actions, brief obeys length/format, reporter tone | `adk eval` with recorded/mocked responses; nightly with real Gemini | CI (mocked), nightly (live) |
| E2E sim | scenarios: mug in view; mug behind couch; no mug; wall ahead; cliff; E-STOP mid-search; brain killed mid-drive; Gemini down; greeter: new person enrols, declines consent, returning known, uncertain → merge, "forget me", two faces, face lost mid-answer, find requested mid-conversation, owner in morning window → brief, E-STOP mid-greeting, Gemini down (greet still works) | pico_sim | CI |
| HIL (bench) | wheels lifted: watchdog kill test (`kill -9` body & brain while driving → stop < 1 s), button, ultrasonic stop with a box, battery thresholds with bench supply | manual checklist + script | before each release |
| Field | real room: 10 find trials, 5 morning briefs, greeter demo (5 people enrolled, re-met next day in different light: ≥ 9/10 correct names, 0 wrong names), privacy audit (pcap shows no audio, images only during grant, no embeddings) | checklist | phase exit |

Safety-critical test cases (must exist and pass; derived with `test-case-design`):
boundary values on every rule threshold (19/20/21 cm, 1999/2000/2001 ms, 6.59/6.6 V),
state-transition coverage of both state machines (every arrow), decision table for
MotionGuard (grant × lease × state × budget), egress decision table (skill × grant ×
purpose × blurred × model capability), matcher bands (0.299/0.30/0.449/0.45 with margin
0.049/0.05), IdentityGuard decision table (grant present × expired × track match ×
name match × utterance match × enrol enabled), GreeterController state-transition
coverage (every arrow), and "no embeddings on the wire" (schema walk + pcap).

---

## 20. Conventions

* Python: `ruff` (incl. `D`, `ANN`, `S`), `black`, `mypy --strict`, radon CC ≤ 5 per
  function (grade A), MI ≥ 75. B only with a written justification in the PR.
  MI exemptions are listed with their justification in `[tool.pico.mi]`
  (pyproject.toml) and must still reach `exempt_floor` (45). Currently only the
  declarative contract schemas are exempt.
* One uv workspace pinned to Python ≥ 3.11 so edge packages install on the Pi's
  Bookworm system Python; brain images run the same lockfile on 3.12.
* Errors: domain exceptions in each package (`SafetyRefused`, `EgressDenied`,
  `InvalidModelOutput`, `BudgetExceeded`, `NoCapableModel`); never swallow — convert to
  a safe state + spoken message.
* Async everywhere on the brain; the daemon is a single-threaded loop + socket server
  thread (no asyncio in the safety path to keep it small and predictable).
* Time: UTC internally, America/Toronto only at the edges (trigger window, speech).
* Every public function has a docstring; every module has an owner package; no
  cross-package private imports (import-linter).
