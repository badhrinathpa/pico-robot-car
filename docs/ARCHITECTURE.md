# Pico — Architecture

> Pico is a SunFounder PiCar-X robot that gives you a spoken **morning briefing**,
> **greets and chats with whoever is in front of it** (remembering faces it has been
> allowed to remember), and, when asked, **finds a lost object** in the room. The robot is a thin, safe "body";
> a MacBook Air is the "brain"; Gemini in the cloud is the "wise friend" it asks for
> hard thinking and seeing.
>
> Companion documents: [`PLAN.md`](PLAN.md) (what we build, in what order),
> [`DESIGN.md`](DESIGN.md) (every interface, schema, state machine and sequence),
> [`pico_architecture.drawio`](pico_architecture.drawio) (diagrams, one tab per view),
> [`explainer.html`](explainer.html) (the whole story, animated, for a five-year-old).

---

## 1. Goals and non-goals

**Goals (v1)**

1. Morning Co-Pilot: when Pico sees your face at your desk (07:00–10:00, once a day) or
   you say "good morning", it looks at you, wiggles hello, and speaks a ~90 s briefing:
   headlines, Brampton weather, its own health, last project session and next steps.
2. Fetch & Find: after the brief (or any time) you say "Hey Pico, find my red mug"; Pico
   asks permission, searches one room at floor level for up to 3 minutes / 15 moves,
   double-checks, and tells you where the object is with a photo on the dashboard.
3. Project memory: "log today's session: …" and "what did we do about the camera?".
4. Safe by construction: no LLM can make the car hit something, keep moving after a
   crash, or send your face/voice to the cloud.
5. Lifecycle-managed: Docker images + Helm charts on Kubernetes (k3s on the Pi,
   OrbStack Kubernetes on the Air); everything auto-starts at power-on.
6. Fully developable without the robot (simulator mode) on the office laptop.
7. Greeter & Conversation ("show-off mode", §6.1): when Pico is switched on, or any
   time a face appears, it turns to look at the person, wiggles hello and says hi. A
   stranger gets a short self-introduction and is asked their name; with their spoken
   permission Pico remembers their face (on the Pi only) and greets them by name next
   time. It then answers their questions until they say bye or walk away.

**Non-goals (v1)**: mapping / SLAM, multi-room navigation, return-to-desk (needs
AprilTags, phase 5), calendar integration, phone notifications, always-on cloud voice,
multi-robot fleets, ROS 2 (the hardware layer is ROS-ready, not ROS-based), face
identity as authentication, voice/speaker recognition, group conversations with
per-speaker attribution.

---

## 2. Architectural principles (load-bearing)

| # | Principle | Consequence |
|---|---|---|
| P1 | **LLMs propose, deterministic code disposes.** | Every motion, egress and state transition is validated by Python guards that fail closed. Prompts are the *least* trusted layer. |
| P2 | **The body is safe even when the brain is dead.** | A tiny systemd safety daemon on the Pi owns all actuators, enforces caps and a heartbeat/lease watchdog, and zeroes motors on any doubt. |
| P3 | **Humans can always stop it, without asking the agent.** | STOP from the HAT button, dashboard and voice go straight to the edge, bypassing every LLM. Only a human can clear a latched STOP. |
| P4 | **Privacy is a rule in code, not a request in a prompt.** | Audio never leaves the Air; face frames **and face embeddings** never leave the Pi; a face is remembered only after a spoken yes (`ConsentGrant`); find frames go to Gemini only under an explicit, session-scoped grant, with faces blurred. |
| P5 | **Degrade, don't die.** | No cloud → short local brief, Find disabled with a spoken reason. No brain → robot idles safely. No search → brief skips that section. |
| P6 | **One responsibility per component; talk through declared contracts.** | Shared Pydantic models in `contracts/`; tools via MCP; streams via WebSocket; no hidden shared state. |
| P7 | **Simulator is first-class.** | Every hardware driver has a sim twin behind the same interface (HAL); the whole stack runs on a laptop. |
| P8 | **Recognition is courtesy, never authority.** | Knowing who you are changes only *what Pico says* (your name, owner gets the morning brief). It never unlocks resume, driving, egress or memory tools. When unsure, Pico asks rather than guesses a name. |

---

## 3. System context

```mermaid
flowchart LR
    U(("You<br/>(Bose headphones)"))
    subgraph Home LAN
        AIR["MacBook Air M1 8GB<br/>Pico BRAIN"]
        PI["PiCar-X / Raspberry Pi 5<br/>Pico BODY"]
    end
    G["Google Gemini API<br/>(paid tier)"]
    N["NVIDIA NIM<br/>(optional fallback)"]
    RSS["RSS feeds<br/>Open-Meteo"]
    OFF["Office M5 Max<br/>(dev only, simulator)"]
    GH["GitHub private repo<br/>+ Actions + GHCR"]

    U -- "voice (Bluetooth)" --> AIR
    AIR -- "speech" --> U
    AIR <-- "MCP + WebSocket (TLS+token)" --> PI
    AIR -- "text, and find-frames under grant" --> G
    AIR -. "text fallback" .-> N
    AIR -- "HTTP GET" --> RSS
    OFF -- "git push" --> GH
    GH -- "images (arm64)" --> AIR
    GH -- "images (arm64)" --> PI
```

The office laptop never connects to the Pi or the Air; it only pushes code.

---

## 4. Deployment view

```mermaid
flowchart TB
    subgraph PI["Raspberry Pi 5 8GB — Raspberry Pi OS Bookworm 64-bit"]
        direction TB
        SD["pico-safety (systemd)<br/>owns motors, steering, pan/tilt,<br/>ultrasonic, grayscale, battery, HAT button"]
        subgraph K3S["k3s single node — ns pico-edge (Helm: pico-edge)"]
            BODY["body pod (hostNetwork, privileged)<br/>MCP server :8443/mcp<br/>WS telemetry/events, MJPEG, /estop<br/>camera hub, face-watch (YuNet),<br/>face-id (SFace), speaker"]
        end
        GAL[("face gallery<br/>/var/lib/pico/faces (hostPath)<br/>encrypted SQLite")]
        BODY -- "unix socket /run/pico/safety.sock" --> SD
        BODY --- GAL
    end

    subgraph AIR["MacBook Air M1 8GB — macOS"]
        direction TB
        VOICE["pico-voice (launchd, native)<br/>openWakeWord 'hey pico', VAD,<br/>whisper.cpp base.en, Piper TTS,<br/>STOP keyword spotter<br/>profiles: personal (Bose) / show (speakerphone)"]
        OLL["Ollama (native)<br/>nomic-embed-text, llama3.2:3b (offline only)"]
        subgraph OK8S["OrbStack Kubernetes — ns pico-brain (Helm: pico-brain)"]
            BRAIN["brain pod<br/>Google ADK runner + agents + guards"]
            DASH["dashboard pod<br/>FastAPI web UI :8080"]
            MEM["memory-mcp pod<br/>SQLite + project_log.md (PVC)"]
            INFO["info-mcp pod<br/>RSS, Open-Meteo, search"]
            SX["searxng pod"]
        end
    end

    BRAIN <-- "ws host.orb.internal:8770" --> VOICE
    BRAIN -- "MCP" --> MEM
    BRAIN -- "MCP" --> INFO
    INFO --> SX
    MEM -- "embeddings host.orb.internal:11434" --> OLL
    BRAIN <-- "MCP + WS over TLS" --> BODY
    DASH -- "POST /estop, /resume (direct)" --> BODY
    VOICE -- "POST /estop (direct)" --> BODY
```

### 4.1 Why things live where they live

| Component | Host | Runs as | Reason |
|---|---|---|---|
| Safety daemon | Pi | **systemd**, outside k8s | Must start before and survive k3s; restart in ~1 s (k8s CrashLoopBackOff can wait minutes); `ExecStopPost` zeroes motors even after a crash. |
| Body / MCP server | Pi | k3s pod (privileged, hostNetwork) | Needs camera + speaker devices; lifecycle via Helm; reachable as `pico.local`. |
| Face recognition + gallery | Pi (inside body pod) | k3s pod, gallery on a hostPath | Face pixels and embeddings must never leave the Pi (P4); SFace is cheap enough for the Pi; hostPath survives pod and chart upgrades. |
| Voice gateway | Air | **launchd**, native | Containers on macOS cannot reach the microphone, Bluetooth audio, or Metal GPU. |
| Ollama | Air | native app | Same reason (Metal). Used for embeddings always and an offline 3B model only when the cloud is down. |
| Brain, dashboard, MCP services, SearXNG | Air | OrbStack k8s pods | Pure Python/network; lifecycle via Helm. |
| Gemini | Google | API | 8 GB Air can't host a vision model next to everything else. |

### 4.2 Resource budgets

| Pi 5 (8 GB) | RAM | | MacBook Air M1 (8 GB) | RAM |
|---|---|---|---|---|
| Raspberry Pi OS | ~0.4 GB | | macOS + apps | ~3.0 GB |
| k3s server+agent | ~0.6 GB | | OrbStack k8s + 5 pods | ~1.5 GB |
| body pod (camera, YuNet, SFace) | ~0.42 GB | | pico-voice (whisper base, Piper, oWW) | ~0.4 GB |
| safety daemon | ~0.08 GB | | Ollama nomic-embed | ~0.3 GB |
| **headroom** | **~6.4 GB** | | **headroom** (llama3.2:3b only when offline, ~2 GB) | **~2.8 GB** |

---

## 5. Component view

```mermaid
flowchart LR
    subgraph contracts["contracts/ (pico_contracts) — frozen Pydantic models"]
    end
    subgraph edge
        HAL["pico_hal<br/>interfaces + real + sim drivers"]
        SAFE["pico_safety<br/>daemon: state machine, caps,<br/>watchdog, sensors, power"]
        BODYP["pico_body<br/>MCP tools, streams, camera hub,<br/>face-watch, face-id + gallery,<br/>motion macros"]
    end
    subgraph brain
        AG["pico_agents<br/>ADK agents + modular prompts"]
        GU["pico_guards<br/>motion guard, egress filter,<br/>output validator, budgets"]
        RT["pico_models<br/>RoutedLlm: Gemini → NIM → Ollama"]
        VO["pico_voice<br/>wake, VAD, STT, TTS, turn-taking"]
        MM["pico_memory_mcp"]
        IM["pico_info_mcp"]
        DB["pico_dashboard"]
    end
    SIM["pico_sim<br/>2D room, fake camera, sim body"]

    SAFE --> HAL
    BODYP --> HAL
    BODYP --> SAFE
    AG --> GU
    AG --> RT
    AG --> BODYP
    AG --> MM
    AG --> IM
    AG --> VO
    DB --> BODYP
    SIM --> HAL
```

Every package depends on `contracts/` and on interfaces, never on another package's
internals. See [`DESIGN.md` §2](DESIGN.md#2-repository-layout) for the tree.

---

## 6. Agent architecture (Google ADK, planner-supervisor)

```mermaid
flowchart TB
    IN["Utterance / FaceEvent"] --> PRE["Deterministic pre-router<br/>(STOP, good night, resume, log, forget me, bye,<br/>pending name / consent / confirm replies)"]
    PRE -->|"safety intents"| DIRECT["Direct handlers (no LLM)"]
    PRE -->|"face_detected / face_lost"| IDR["IdentityRouter (deterministic)<br/>owner ∧ morning window → brief, else greeter"]
    IDR --> GR["greeter (GreeterController: custom BaseAgent,<br/>deterministic state machine)"]
    IDR --> MB
    PRE -->|"everything else"| SUP["pico_supervisor (LlmAgent)<br/>chooses ROUTE only"]
    SUP --> MB["morning_brief (SequentialAgent)"]
    SUP --> FF["find_object (FindController: custom BaseAgent,<br/>deterministic state machine)"]
    SUP --> ML["memory_agent (LlmAgent + memory-mcp)"]
    SUP --> CH["chat_agent (LlmAgent + info-mcp search)"]

    MB --> PAR["context_gather (ParallelAgent)<br/>health · news · weather · memory recap"]
    MB --> WR["brief_writer (LlmAgent)"]
    MB --> VAL["script_validator (deterministic)"]
    MB --> SPK["speaker (deterministic)"]

    FF --> TP["target_parser (LlmAgent)"]
    FF --> SJ["scene_judge (LlmAgent, vision)"]
    FF --> ST["search_strategist (LlmAgent)"]
    FF --> RP["reporter (LlmAgent)"]

    GR --> TPL["greeting templates (deterministic)"]
    GR --> NX["name_extractor (LlmAgent, fallback only)"]
    GR -->|"CONVERSE turns"| CH

    classDef det fill:#e8f5e9,stroke:#2e7d32;
    classDef llm fill:#e3f2fd,stroke:#1565c0;
    class PRE,DIRECT,VAL,SPK,FF,PAR,IDR,GR,TPL det;
    class SUP,WR,TP,SJ,ST,RP,ML,CH,NX llm;
```

* **Green = deterministic, blue = LLM.** The supervisor picks *which* skill runs; it
  never moves the robot, never decides a safety outcome, never grants egress.
* Find is a **deterministic state machine** (`FindController`) that *calls* LLM
  sub-agents for perception and suggestions; budgets, confirmation, voting thresholds
  and motion validation are Python.
* Guards are wired as ADK callbacks on every agent:
  `before_model_callback → EgressFilter`, `before_tool_callback → MotionGuard +
  ToolAllowlist`, `after_model_callback → OutputValidator`. Any guard failure aborts
  the step and the controller moves to a safe state.
* Per-turn iteration cap (12 model calls) → spoken apology + safe idle.

### 6.1 Greeter & Conversation ("show-off mode")

```mermaid
flowchart LR
    subgraph PI["Pi — body pod (no LLM, nothing leaves)"]
        CAM["CameraHub"] --> FW["FaceWatch<br/>YuNet · tracker · centring<br/>idle look-around"]
        FW --> FID["FaceRecognizer<br/>SFace 128-d · quality gate<br/>3-band matcher"]
        FID <--> GAL[("Gallery<br/>encrypted SQLite<br/>≤ 50 people")]
    end
    subgraph AIR["Air — brain pod"]
        IDR["IdentityRouter"] --> GC["GreeterController<br/>(deterministic FSM)"]
        GC --> TPL["templates +<br/>self_facts"]
        GC --> NC["NameCapture<br/>regex → name_extractor → validator"]
        GC --> CH["chat_agent<br/>(persona + self_facts + search)"]
        GC --> IG["IdentityGuard<br/>ConsentGrant / ForgetGrant"]
    end
    V["pico-voice<br/>(show profile: speakerphone)"]
    FID -- "face_detected{track, match, name?}<br/>face_lost — no pixels, no embeddings" --> IDR
    IG -- "enroll_face / confirm_identity /<br/>forget_person (MCP)" --> FID
    GC <--> V
```

* **The Pi decides who it is; the brain decides what to say.** FaceWatch tracks faces
  and picks the *primary* one (largest, nearest the centre). On a new stable track the
  FaceRecognizer embeds 3 good-quality crops with SFace and matches them against the
  gallery. Only the match result leaves the Pi: `known` with name and role,
  `uncertain`, or `unknown`.
* **GreeterController** (deterministic state machine, DESIGN §8.8): known people get a
  named greeting; uncertain people are asked to remind Pico of their name (nothing is
  guessed); strangers get the self-introduction and "what's your name?". A new name is
  followed by the consent question. Only a spoken yes, captured by the pre-router as a
  `ConsentGrant`, lets `IdentityGuard` pass `enroll_face`.
* **Conversation mode**: after the greeting, every reply re-opens a 20 s listening
  window while a face is in view, so guests need no wake word. Questions go to
  `chat_agent`, or to the supervisor if they ask for a skill such as "find my keys".
  The session ends on "bye" or after 30 s with no face and no speech.
* **Owner-aware**: a face recognised as the owner inside the morning window starts
  the morning brief (once a day); everyone else, and the owner outside the window,
  gets the greeter.
* **Power-on**: once `robot_ready` arrives, face-watch starts straight away. If someone
  is in front of Pico, they are greeted within seconds. If nobody is, Pico plays the
  awake cue and slowly pans its camera to look for people (camera servos only, the
  wheels never move).

---

## 7. Safety architecture (defence in depth)

```mermaid
flowchart TB
    L4["L4 Prompts — persona, behaviour (least trusted)"]
    L3["L3 Brain guards — confirmation, budgets, tool allowlist,<br/>action schema, egress filter, iteration cap"]
    L2["L2 Body server — auth token + TLS, schema validation,<br/>rate limit, motion lease, macro expansion"]
    L1["L1 Safety daemon — speed/steer caps, ultrasonic stop,<br/>cliff stop, max move 2 s, heartbeat + lease watchdog,<br/>latched E-STOP, battery shutdown"]
    L0["L0 Hardware — HAT USR button, power switch, battery BMS"]
    H["Human STOP paths: HAT button → L1 · dashboard → L2 · voice → L2"]
    L4 --> L3 --> L2 --> L1 --> L0
    H -.-> L1
```

Key rules (full table in [`DESIGN.md` §5](DESIGN.md#5-safety-daemon-pico_safety)):

* Forward motion refused if ultrasonic < 20 cm (speed halved < 40 cm). Reverse is
  blind → max 25 cm at speed ≤ 20.
* Every motion command is time-bounded (≤ 2 s) **and** requires a valid motion lease
  renewed by the brain every 300 ms; lease or body heartbeat lost for 1 s → stop.
* Any sensor read failure → E-STOP (fail closed).
* E-STOP latches; **only a human** (HAT button, dashboard Resume, voice "Pico resume")
  can clear it. No MCP tool exists for resume.
* Driving requires an explicit spoken "yes" captured in session state; the guard
  checks for the grant token, not the model's word.

---

## 8. Data and privacy architecture

| Data | Where created | Where it may go | Persisted? | Enforced by |
|---|---|---|---|---|
| Raw audio | Air (headphones) | nowhere (Air RAM only) | no | voice gateway design (no network sink) |
| Transcripts | Air | brain → Gemini (text) | session only; logs redact | EgressFilter allows text |
| Face-watch frames | Pi | nowhere (Pi RAM only) | no | body: face-watch has no egress path |
| Face embeddings (SFace, 128-d) | Pi | nowhere; track embeddings live in RAM until 60 s after the face is lost | only after a `ConsentGrant`: encrypted gallery on the Pi; deleted by "forget me", the dashboard, or after 180 days unseen | contracts carry no embedding fields; IdentityGuard; body has no egress path for them |
| Person name, role, last seen | Pi gallery | brain (event text) → Gemini as conversation context | Pi gallery only (with the embeddings) | `PersonSummary` is the only identity shape that leaves the Pi |
| Conversation transcript | Air | brain → Gemini (text) | session only (last 6 turns), logs redact | EgressFilter allows text |
| Find frames | Pi | Air → Gemini **only** with active `EgressGrant` (find skill, user said yes, session live); faces blurred on Pi; ≤ 640 px JPEG | found-photo kept locally 7 days | body blur + EgressFilter |
| Project log | Air | Gemini (as text context for brief) | SQLite + `project_log.md` | user's own notes; local disk |
| Robot telemetry | Pi | Air | ring buffer only | — |
| Secrets | k8s Secrets | — | yes | never in images / git / office Mac |

---

## 9. Network and security

* Pi and Air on the same home Wi-Fi; Pi advertises `pico.local` (mDNS/Avahi).
* Body server: HTTPS :8443 with a cert from a self-made home CA (`scripts/make-ca.sh`);
  brain/dashboard/voice pin that CA. Every request needs `Authorization: Bearer
  $PICO_TOKEN` (k8s Secret on both sides, launchd env on the Air).
* `/resume` requires a separate `PICO_HUMAN_TOKEN` held only by the dashboard and the
  voice gateway — the brain pod never has it.
* No port forwarding / internet exposure. Outbound only: Gemini, NIM, RSS, Open-Meteo,
  SearXNG upstreams, GHCR.

---

## 10. Lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant SW as Power switch
    participant SD as pico-safety (systemd)
    participant K as k3s
    participant B as body pod
    participant BR as brain (Air)
    SW->>SD: Pi boots
    SD->>SD: zero motors, state LOCKED
    SD->>K: (independent) k3s.service starts
    K->>B: recreate body pod
    B->>SD: hello(version) + heartbeat 250 ms
    SD-->>B: state READY
    B->>B: readiness OK (camera, socket)
    BR->>B: connect MCP + WS (retry/backoff)
    B-->>BR: event robot_ready
    BR->>B: play_cue("awake")
    Note over BR: greeter + morning trigger armed
    B-->>BR: face_detected (if someone is in front) → greeter says hi
```

* **Shutdown**: "Pico, good night" → brain → `prepare_shutdown` → daemon locks motors,
  centres servos → body plays "shutting down, switch me off when the green light stops"
  → daemon runs `systemctl poweroff`. Low battery (< 6.6 V for 10 s) does the same
  automatically.
* **Upgrades**: CI builds tagged arm64 images → `helm upgrade` (phase 5: Argo CD). The
  safety daemon is versioned separately; the socket handshake rejects incompatible
  major versions (body stays unready → robot cannot move).

---

## 11. Failure modes

| Failure | Detection | Behaviour |
|---|---|---|
| Brain pod crash / Air sleeps / Wi-Fi drop | lease expiry (1 s) | motors stop; robot idles; brief/find abort; reconnect with backoff |
| Body pod crash | daemon heartbeat timeout (1 s) | motors stop; k3s restarts pod; daemon stays READY-pending until hello |
| Safety daemon crash | systemd | `ExecStopPost` zeroes motors; restart in 1 s; body sees socket loss → unready |
| Ultrasonic / grayscale read error | daemon | E-STOP latched; spoken notice |
| Gemini down / rate-limited | circuit breaker (2 failures / 8 s timeout) | NIM if configured, else Ollama 3B text: short brief, Find disabled with reason |
| Search/RSS down | info-mcp timeout 5 s | brief omits that section ("news is napping today") |
| LLM returns malformed JSON | OutputValidator | 1 retry, then fail closed (abort step, safe state) |
| Vision false positive | 2-of-3 verification with distinct viewpoints | candidate rejected, search continues |
| Wake-word false trigger | no speech within 4 s | silently returns to idle |
| Battery low | daemon voltage monitor | warn at 7.0 V; auto shutdown at 6.6 V |
| Face recogniser error / model missing | body | `face_detected` sent with `match=unknown, quality_ok=false`; greeter says a generic hi and does not offer enrolment |
| Gallery unreadable (bad key, corrupt file) | body at startup | recognition disabled (everyone is `unknown`), enrolment refused, dashboard shows "gallery offline"; never recreates the file silently |
| Ambiguous match | matcher bands | `uncertain` → Pico asks for the name; never guesses |
| Gemini down during conversation | breaker | greetings still work (templates); answers fall back to Ollama 3B, or "my thinking cloud is offline, ask me again later" |
| Face lost mid-conversation | `face_lost` + 30 s timer | conversation continues while speech continues; ends quietly after 30 s of no face and no speech |

---

## 12. Technology stack

| Concern | Choice |
|---|---|
| Agent framework | Google ADK (Python) — LlmAgent, Sequential/Parallel agents, custom BaseAgent, McpToolset, callbacks |
| Models | Gemini Flash (paid) primary; NVIDIA NIM Nemotron optional; Ollama `llama3.2:3b` offline; `nomic-embed-text` embeddings |
| Robot tools | MCP (streamable HTTP) via the official `mcp` Python SDK |
| Streams | WebSocket (telemetry, events, voice), MJPEG (dashboard video) |
| Hardware | `robot_hat`, `picarx`, `picamera2`, OpenCV YuNet face detection, OpenCV SFace face recognition (`face_recognition_sface_2021dec.onnx`) |
| Voice | openWakeWord (custom "hey pico"), Silero VAD, whisper.cpp `base.en`, Piper `en_US-lessac-medium` |
| Info | RSS (feedparser), Open-Meteo, SearXNG + `ddgs` fallback |
| Memory | SQLite + `sqlite-vec`, `project_log.md` |
| Runtime | k3s (Pi), OrbStack Kubernetes (Air), Helm 3, systemd, launchd |
| Build | Python 3.12 (brain), 3.11 (edge — Bookworm system Python for picamera2), `uv`, Docker buildx arm64, GitHub Actions, GHCR |
| Quality | ruff, black, mypy --strict, pytest (≥ 85 %), radon grade A, `adk eval` |
