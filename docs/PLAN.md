# Pico — Project Plan

> **Status:** design complete, awaiting sign-off. No code is written until the design
> (this plan, [`ARCHITECTURE.md`](ARCHITECTURE.md), [`DESIGN.md`](DESIGN.md),
> [`pico_architecture.drawio`](pico_architecture.drawio)) is approved.
> Kid-friendly walkthrough: [`explainer.html`](explainer.html).
>
> **Amendment A1 (2026-12-22): Greeter & Conversation ("show-off mode").** Adds
> decisions D24–D33, Phase 2.5, and matching sections in ARCHITECTURE §6.1 and DESIGN
> §6.5, §8.8. Also awaiting sign-off.

---

## 1. One-paragraph summary

Pico is a SunFounder PiCar-X robot that wakes up with you. When it sees your face at
your desk in the morning (or you say "good morning"), it turns its camera to look at
you, wiggles hello, and speaks a 90-second briefing into your Bose headphones:
headlines, Brampton weather, its own health, what you did last session and what's
next. Then you can say "Hey Pico, find my red mug": it asks permission, drives around
the room looking, double-checks, and tells you where it is with a photo. When you
switch it on to show it off, it looks at whoever is in front of it, says hi,
introduces itself, asks their name (and, with their permission, remembers their face
so it greets them by name next time), and answers their questions. The robot is a
thin, safe body (Raspberry Pi 5); an 8 GB M1 MacBook Air is the brain (Google ADK
agents, voice, memory, dashboard); Gemini in the cloud does the hard thinking and
seeing. Safety, privacy and permission rules are deterministic code, never prompts.

---

## 2. Decision log

| # | Decision | Alternatives considered | Why |
|---|---|---|---|
| D1 | v1 = **Morning Co-Pilot + Fetch & Find** on a skills platform | any single project of the six; "Where's my stuff" | Morning brief is low-risk and useful daily; Find exercises the full perceive-think-act loop; platform makes the other ideas plug-ins later |
| D2 | Robot: PiCar-X, Pi 5 8 GB, Robot HAT v4; HAT speaker for cues only; **no robot mic** | USB mic on robot | Motor noise, distance from user; headphones are better |
| D3 | Brain host: **MacBook Air M1 8 GB** | office M5 Max (can't reach the Pi), Pi as brain | Personal machine on the home network; Pi stays thin and safe |
| D4 | Office M5 Max = **dev only** (simulator + local `gemma4`), no personal keys, never connects to the robot | — | Corporate network isolation |
| D5 | Framework: **Google ADK** with planner-supervisor; deterministic guards in callbacks | LangGraph, tinyagent, PydanticAI | Native Gemini, MCP toolsets, Sequential/Parallel agents, callbacks for guards |
| D6 | Models: **Gemini Flash (paid)** primary for text + vision; NIM Nemotron optional fallback; Ollama `llama3.2:3b` offline | NIM primary, local VLM | 8 GB Air can't host a VLM next to k8s; ADK-native; paid tier excludes training on data |
| D7 | Robot interface: **MCP tools + WebSocket streams**; ROS-ready HAL | ROS 2, plain REST | Agents discover tools; no encoders/lidar so ROS 2 nav adds little now |
| D8 | **Safety daemon under systemd**, sole owner of actuators, outside k8s | in k8s | Survives k3s issues; restarts in 1 s; `ExecStopPost` zeroes motors after crashes |
| D9 | Deployment: Dockerfiles + Helm; **k3s on Pi**, **OrbStack Kubernetes on Air**; voice + Ollama native (launchd) | kind; Docker Desktop; one cross-machine cluster | k3s is built for ARM edge; kind is for test clusters; macOS containers can't reach mic/Bluetooth/GPU |
| D10 | Voice: Bose headphones on the Air; local **"Hey Pico"** (openWakeWord), whisper.cpp, Piper; 10 s follow-up window | Gemini Live, push-to-talk only | Audio never leaves home; free; good enough quality |
| D11 | Morning trigger: face at desk 07:00–10:00 **or** "good morning"; once a day (auto) | schedule only | Delight + explicit control |
| D12 | Brief: ~90 s plain speech; news (RSS), weather (Open-Meteo), health, project recap + next steps; no calendar in v1 | Tavily search | Free, no keys, reliable |
| D13 | Follow-up search: SearXNG in-cluster, `ddgs` fallback | Tavily | Free, self-hosted |
| D14 | Memory: SQLite + sqlite-vec + `project_log.md`, `nomic-embed-text` | ChromaDB | Lightweight, readable, local |
| D15 | Privacy: audio never leaves the Air; face frames never leave the Pi; **find frames to Gemini only under a session grant, faces blurred** | strict local only | 8 GB Air can't do local vision well; grant + blur keeps risk minimal |
| D16 | Find bounds: one room, floor level, from desk, **ask before driving**, 3 min / 15 moves, 2-of-3 verification; stops where it is (no return-to-desk until AprilTags) | free roaming | Safe, testable |
| D17 | Dashboard on the Air with **direct STOP** + human-only Resume | none | Safety requirement |
| D18 | Network: same Wi-Fi, `pico.local`, TLS (home CA) + bearer token; separate HUMAN token for resume | open LAN API | Neighbours/guests can't drive it |
| D19 | Power: auto-start everything at power-on; **"Pico, good night"** clean shutdown; auto-shutdown on low battery | pull the plug | SD card / k3s datastore corruption |
| D20 | Persona: "Pico", friendly, lightly playful, short replies | — | — |
| D21 | Repo: monorepo `pico/`, private GitHub, Actions → GHCR arm64 images | Cursor-hosted | Standard CI/CD |
| D22 | Python 3.12 (brain), 3.11 (edge: Bookworm system Python for picamera2); uv, ruff, black, mypy --strict, ≥ 85 % coverage, radon A | single version | picamera2 is distributed via apt for system Python |
| D23 | AprilTags (tag36h11, printed) and return-to-desk in **phase 5** | v1 | Keep v1 small |
| D24 | Add a **Greeter & Conversation** skill ("show-off mode"): at power-on and whenever a face appears, Pico looks at the person, says hi, introduces itself to strangers, then holds a question-and-answer conversation | morning trigger only | Best demo of the robot; reuses face-watch, voice, `chat_agent` |
| D25 | **Face recognition runs on the Pi** with OpenCV **SFace** (128-d embedding), paired with the existing YuNet detector; embeddings and the face gallery never leave the Pi | Gemini vision; dlib `face_recognition`; InsightFace on the Air | Keeps P4 (face pixels never leave the Pi); SFace is ~37 MB and ~15 ms per face on a Pi 5; same OpenCV model zoo as YuNet |
| D26 | **One-encounter enrolment, consent-gated**: Pico asks the person's name, then "Can I remember your face so I can say hi next time?"; only a spoken yes (deterministic `ConsentGrant`) stores the face | silently enrol every face | Faces are biometric data (PIPEDA / Ontario; BIPA-style laws elsewhere); guests must opt in; a deterministic grant, not the LLM, authorises the write |
| D27 | Recognition is **courtesy, never authority**: a recognised face unlocks nothing (not resume, not driving, not memory) | owner face as authentication | A printed photo fools face recognition; a misidentification must only ever cost a wrong greeting |
| D28 | **Avoid wrong names**: three match bands — known (cosine ≥ 0.45 and ≥ 0.05 ahead of the runner-up), uncertain (0.30–0.45 → "have we met? remind me your name"), unknown (< 0.30) | single threshold 0.363 (OpenCV default) | Greeting someone by the wrong name is the worst demo failure; asking is cheap |
| D29 | Show-mode audio: a **USB speakerphone** (with echo cancellation) or the MacBook's built-in mic/speakers, plugged into the Air and placed beside the robot; chosen by `voice.profile: show` | robot-mounted USB mic streaming to the Air | Guests won't wear your Bose; audio still never leaves the Air; a robot mic is a phase 5 option |
| D30 | **Conversation mode**: while a face is in view, every reply re-opens a 20 s listening window (no wake word); ends on "bye" or after 30 s with no face and no speech. One mic can't tell who spoke, so the primary (largest) face is assumed to be the speaker | wake word on every turn | Natural for guests; bounded by face presence |
| D31 | Greetings and the self-introduction are **deterministic templates** (no LLM); questions are answered by `chat_agent` with persona + `self_facts.md` + web search | LLM-written greeting | "Hi" in < 2.5 s, works offline, can't say anything odd on first contact |
| D32 | Gallery management: "Pico, forget me" (deterministic pre-router + confirmation), dashboard **People** page (rename, delete, mark owner), auto-expire people unseen for 180 days, at most 50 people | keep forever | Right to be forgotten; bounded storage |
| D33 | Morning brief becomes **owner-aware**: a face starts the brief only if it is the owner (role set on the dashboard); everyone else gets the greeter. With no owner enrolled, any face triggers it as before | any face | Guests shouldn't hear your project log read aloud |

---

## 3. Scope

**In v1 (phases 0–4, incl. 2.5):** everything in D1–D22 and D24–D33.

**Not in v1 (greeter):** group conversations with per-speaker attribution, speaker
(voice) recognition, remembering facts about people beyond name / role / last seen,
emotion or age estimation, using face identity for any permission.

**Phase 5 (hardening/extensions):** AprilTags landmarks + return-to-desk, read-only
root filesystem on the Pi, Argo CD GitOps, phone notifications (ntfy), Prometheus
metrics, Helm chart polish.

**Later skills on the same platform:** Anomaly Guard patrol, Voice Tour Guide /
Mapper, Puzzle Solver, Tidy-Up Coach, "Where's my stuff" object memory, Hide & Seek.

**Out of scope:** SLAM, multi-room navigation, calendar, cloud voice, multi-robot.

---

## 4. Shopping / prep list

| Item | Needed by | Notes |
|---|---|---|
| Bose headphones (with mic) paired to the Air | Phase 2 | Any Bluetooth headset with a mic works |
| USB speakerphone with echo cancellation (e.g. Jabra Speak, Anker PowerConf) | Phase 2.5 | For show mode; MacBook built-in mic/speakers work as a fallback |
| 2× 18650 batteries + charger (PiCar-X pack) | Phase 1 | for battery thresholds testing use a bench supply if available |
| microSD 32 GB+ (A2) or, better, an NVMe/USB SSD for the Pi | Phase 1 | SSD greatly reduces corruption risk |
| Printed AprilTags (tag36h11, IDs 0–5, ~10 cm) | Phase 5 | free PDFs |
| Gemini API key with billing enabled | Phase 3 | AI Studio pay-as-you-go |
| NVIDIA API key | optional | fallback only |
| A box/foam block and a "cliff" mock (table edge with guard) | Phase 1 | for safety tests (wheels lifted first!) |

---

## 5. Phased plan

Each phase ends with a demo and an exit checklist. Estimates assume evenings/weekends
(~8–10 h/week) and are indicative.

### Phase 0 — Foundations (≈ 1.5 weeks)

**Progress (2026-12-22):** 0.1 done (uv workspace, ruff/black/mypy --strict/pytest/
xenon/MI/import-linter gates via `make check`, pre-commit with gitleaks; no GitHub
remote or CI yet). 0.2 done and **approved 2026-12-22, tagged `contracts-v1.0`**:
15 modules, 247 tests, 99.8 % coverage, JSON-schema snapshot pinned at contract 1.0.
Contracts are now frozen: any schema change needs a `CONTRACT_VERSION` bump.

| # | Task | Output |
|---|---|---|
| 0.1 | Create private GitHub repo `pico/`, uv workspace, pre-commit (ruff, black, mypy, gitleaks) | repo skeleton |
| 0.2 | `contracts/` package: all models in DESIGN §3 (incl. `identity.py` for the greeter) + JSON-schema snapshots + version handshake | **frozen contracts v1.0** (review gate) |
| 0.3 | `pico_hal` interfaces + sim drivers; `pico_sim` World + scenario loader + photo bank stub | sim runs headless |
| 0.4 | `pico_safety` daemon: state machine, rules R1–R14, watchdog, socket server — **test-first** against sim HAL | ≥ 95 % coverage on safety |
| 0.5 | CI: lint, types, tests, coverage, radon, import-linter, contract snapshot | green pipeline |
| 0.6 | ADR folder seeded from §2 | `docs/adr/` |

**Exit:** contracts approved and tagged; safety daemon passes all boundary and state
transition tests in sim; CI fails on any gate breach.

### Phase 1 — Body on the robot (≈ 2 weeks)

| # | Task | Output |
|---|---|---|
| 1.1 | Pi setup: Raspberry Pi OS Bookworm 64-bit, SunFounder `robot_hat`/`picarx`/`vilib` install + calibration, speaker enable, camera test | working hardware |
| 1.2 | `pico_hal.real` drivers; measure `cm_per_s_at_speed_30`, grayscale floor/cliff values | `safety.yaml` calibrated |
| 1.3 | Install `pico-safety` systemd unit + stop script; HIL watchdog tests (wheels lifted) | HIL checklist pass |
| 1.4 | `pico_body`: camera hub, MCP tools, macros (advance/reverse/turn/three-point), streams, `/estop`, `/resume`, auth, TLS | body server |
| 1.5 | `make-ca.sh`, tokens; k3s install; `pico-body` Dockerfile (arm64); Helm chart `pico-edge` | `helm install pico-edge` works |
| 1.6 | Reboot test: power-cycle → daemon LOCKED → READY → body ready → cue | auto-start verified |
| 1.7 | Take room photo bank for the simulator | `sim/scenarios/home/` |

**Exit:** from the office Mac (sim) and the Air (real): MCP client can `scan`,
`advance 30`, `turn left 90`; box at 18 cm → refused; `kill -9` body while driving
→ stop < 1 s; HAT button → E-STOP; power-cycle → ready in < 2 min.

### Phase 2 — Voice and dashboard (≈ 2 weeks)

| # | Task | Output |
|---|---|---|
| 2.1 | `pico_voice`: device selection (Bose), openWakeWord (`hey_jarvis` placeholder), Silero VAD, whisper.cpp base.en, Piper, turn FSM, WS server | talk ↔ echo bot |
| 2.2 | StopSpotter → `/estop`; "pico resume" → `/resume`; hotkey | voice STOP < 1.5 s |
| 2.3 | Train custom "hey pico" openWakeWord model; tune threshold (false-accepts < 1/hour) | `hey_pico.onnx` |
| 2.4 | launchd plist + `install-air.sh`; OrbStack Kubernetes; Ollama login item | auto-start on Air |
| 2.5 | `pico_dashboard`: live video, STOP/Resume, telemetry, conversation pane | dashboard |
| 2.6 | Brain skeleton: ADK runner, PreRouter, TurnHandler, voice + body WS clients, RoutedLlm with breaker, guards skeleton, Helm chart `pico-brain` | "Hey Pico, what's your battery?" works |

**Exit:** wake word → spoken answer round trip < 4 s (p50); STOP by voice/dashboard
verified; Air reboot → everything back without touching it.

### Phase 2.5 — Greeter & Conversation, "show-off mode" (≈ 2 weeks)

Depends on Phase 1 (camera, pan/tilt) and Phase 2.6 (brain skeleton, voice). Comes
before the Morning Co-Pilot because it delivers face-watch and is the best demo.

| # | Task | Output |
|---|---|---|
| 2.5.1 | Face-watch on the Pi (YuNet): tracker with track ids, primary-face selection, centring P-controller, wiggle, idle look-around, `face_detected` / `face_lost` events; runs any time `greeter.enabled` | face events |
| 2.5.2 | `FaceRecognizer` (SFace) + quality gate + three-band matcher + encrypted gallery (SQLite on a hostPath) + MCP tools `confirm_identity`, `enroll_face`, `forget_person`, `list_people` + `/people` endpoints — **test-first**, boundary tests on every threshold | recognition on Pi |
| 2.5.3 | `GreeterController` state machine, greeting templates (`config/greetings.yaml`), `self_facts.md`, `NameCapture` (regex → `name_extractor` LLM fallback → deterministic validator), `ConsentGrant` / `ForgetGrant`, `IdentityGuard` | greeter skill |
| 2.5.4 | Conversation mode: `SpeakRequest.follow_up_s` / `expect`, voice `show` profile (speakerphone, half-duplex), `chat_agent` with persona + `self_facts` + person context + last 6 turns; pre-router intents `bye`, `forget me`, name/consent replies | Q&A with guests |
| 2.5.5 | `IdentityRouter` (owner-aware morning precedence); dashboard **People** page (list, rename, delete, mark owner) | owner role |
| 2.5.6 | Sim: scripted face-event source + scenarios (new person, returning, uncertain, declines consent, "forget me", two faces, face leaves mid-sentence, offline, E-STOP mid-greeting) in CI | sim e2e |
| 2.5.7 | Field demo: 5 people, enrol, re-meet next day under different lighting; tune thresholds | trial report |

**Exit:** power on with someone in front → greeting within 5 s of `robot_ready`; a
newly stable face → first word spoken < 2.5 s (p50); 5 enrolled people re-met next day
→ ≥ 9/10 greeted by the correct name and **0 wrong names** (uncertain is allowed);
declining consent leaves no gallery row; "forget me" removes the person and their
embeddings; pcap shows no face pixels or embeddings leaving the Pi; conversation
answers "what can you do?" correctly from `self_facts`.

### Phase 3 — Morning Co-Pilot (≈ 2 weeks)

| # | Task | Output |
|---|---|---|
| 3.1 | `info_mcp`: RSS headlines, Open-Meteo, SearXNG (+ ddgs), read_headline | info service |
| 3.2 | `memory_mcp`: schema, log/search/next-steps/brief history, markdown export, embeddings | memory service |
| 3.3 | Owner-aware `MorningTrigger` on top of the face-watch delivered in 2.5.1 | face trigger |
| 3.4 | `MorningTrigger`, morning_brief Sequential/Parallel agents, brief_writer prompt, ScriptValidator + template fallback | brief |
| 3.5 | Follow-up window: "tell me more about the second story", "log today's session…", memory_agent, chat_agent | follow-ups |
| 3.6 | Offline mode: breaker → Ollama 3B short brief; dashboard "degraded" | degrade path |
| 3.7 | `adk eval` sets for supervisor routing + brief format | evals |

**Exit:** five mornings in a row: brief starts within 10 s of sitting down, ≤ 230
words, all sections present (or gracefully skipped), once per day; offline drill
passes; pcap shows no audio/face images leaving the LAN.

### Phase 4 — Fetch & Find (≈ 3 weeks)

| # | Task | Output |
|---|---|---|
| 4.1 | Face blur on find frames (fail closed), `scan`/`snapshot` purposes | privacy blur |
| 4.2 | EgressFilter + EgressGrant/ConfirmGrant lifecycle | egress gate |
| 4.3 | MotionGuard full decision table; budgets; lease renewal task | motion gate |
| 4.4 | FindController state machine + target_parser, scene_judge, strategist, reporter prompts (strict JSON) | find skill |
| 4.5 | Approach + 2-of-3 verification + blacklist bearings | verification |
| 4.6 | Sim e2e scenarios (in view, behind couch, absent, wall, cliff, E-STOP mid-search, brain killed, Gemini down) | CI e2e |
| 4.7 | Dashboard find view + found photo card; `find_history` | UI |
| 4.8 | Field trials: 10 runs in your room, tune thresholds | trial report |

**Exit:** ≥ 7/10 real trials find a visible floor-level object within 3 min; 0
collisions; 0 false "found" reports in 10 trials with the object absent; every abort
path speaks a clear reason; privacy audit passes.

### Phase 5 — Hardening and extensions (ongoing)

AprilTag detection on the Pi (`pupil-apriltags`) → landmark-relative location hints +
return-to-desk; read-only root FS (overlayfs) or SSD boot; Argo CD on both clusters;
ntfy phone notifications with found photo; Prometheus metrics + Grafana; low-battery
"go home"; next skill (Anomaly Guard is the natural successor — it reuses scan,
judge, tags and memory).

---

## 6. Milestone timeline

```mermaid
gantt
    dateFormat  YYYY-MM-DD
    title Pico v1 (indicative, evenings/weekends)
    section Foundation
    Phase 0 Foundations        :p0, 2027-01-04, 11d
    section Body
    Phase 1 Body on robot      :p1, after p0, 14d
    section Voice
    Phase 2 Voice + dashboard  :p2, after p1, 14d
    section Skills
    Phase 2.5 Greeter + Chat   :p25, after p2, 14d
    Phase 3 Morning Co-Pilot   :p3, after p25, 14d
    Phase 4 Fetch & Find       :p4, after p3, 21d
    section Hardening
    Phase 5 Hardening          :p5, after p4, 21d
```

Phase 2 voice work (2.1–2.3) can run in parallel with Phase 1 on the office Mac
because it only depends on `contracts/`.

---

## 7. Work breakdown by component (who-owns-what)

| Package | Phase | Depends on | Parallel-safe after contracts? |
|---|---|---|---|
| `contracts` | 0 | — | — (serial, frozen) |
| `pico_hal` + `pico_sim` | 0 | contracts | yes |
| `pico_safety` | 0–1 | hal | yes |
| `pico_body` | 1 | hal, safety socket protocol | yes |
| `pico_body` face-id + gallery (`face_watch`, `face_id`, `gallery`) | 2.5 | contracts (`identity.py`), camera hub | yes |
| `pico_voice` | 2 | contracts | yes |
| `pico_dashboard` | 2 | body HTTP API | yes |
| `pico_info_mcp`, `pico_memory_mcp` | 3 | contracts | yes |
| `pico_models`, `pico_guards` | 2–4 | contracts | yes |
| `pico_agents` (orchestration) | 2–4 | everything | **no — serial join** |
| Helm/Docker/systemd/launchd | 1–2 | packages | yes |

---

## 8. Acceptance criteria (v1 definition of done)

1. **Safety:** all rules R1–R14 have boundary tests; HIL watchdog test passes
   (stop < 1 s after brain/body death); 3 STOP paths verified with timings; agent has no
   resume capability (verified by test enumerating MCP tools).
2. **Privacy:** egress decision-table tests pass; 30-minute pcap during brief + find +
   greeter shows no audio, no images outside find grants, no face pixels (blur verified
   on sample frames), no face embeddings; enrolment impossible without a
   `ConsentGrant` (decision-table test); "forget me" and dashboard delete verified.
3. **Function:** Phase 2.5, 3 and 4 exit criteria met.
4. **Resilience:** offline drill, Wi-Fi drop drill, power-cycle drill all pass.
5. **Ops:** `helm install` from clean clusters on both machines; power-on → ready
   < 2 min unattended; "good night" → clean poweroff.
6. **Quality:** CI gates green (ruff, black, mypy --strict, coverage ≥ 85 %,
   radon A, import-linter, gitleaks, contract snapshot, sim e2e, adk eval).
7. **Docs:** README per package, runbooks (install Pi, install Air, recover from
   E-STOP, rotate tokens, update models), ADRs, this plan updated as-built.

---

## 9. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| 8 GB Air memory pressure (macOS + OrbStack + whisper) | M | M | budgets in ARCH §4.2; whisper base; 3B model only when offline; monitor with Activity Monitor during Phase 2 exit |
| picamera2 inside a container on Pi 5 | M | M | Debian bookworm + RPi apt repo image, privileged, `/run/udev` mount; fallback: body as systemd service with same Helm-managed config (documented) |
| Custom "hey pico" wake word accuracy | M | L | placeholder model; hotkey fallback; tune threshold; retrain with more synthetic voices |
| Bluetooth HFP "call quality" audio | H | L | acceptable for speech; option to use MacBook speakers for output |
| Gemini vision false positives | M | M | 2-of-3 verification with viewpoint change; "present=false when unsure"; thresholds tuned in trials |
| No wheel odometry → imprecise moves | H | L | time-based moves with calibration; vision-closed-loop approach; AprilTags in phase 5 |
| Ackermann steering in tight spaces | M | L | three-point-turn macro; strategist told about turn radius; guard fallback action |
| Ultrasonic misses thin/soft/angled obstacles | M | M | low speed caps, 2 s moves, grayscale cliff, wheels-lifted testing, keep fragile items out of the search area |
| Hard power-off corrupts SD | M | M | good-night shutdown, low-battery shutdown, SSD, read-only FS in phase 5 |
| Gemini cost creep | L | L | Flash tier, 40 calls/find, 1 call/brief, budget alerts in Google Cloud |
| Company policy on office laptop | L | M | no personal keys/robot access there; check policy (your call) |
| Face recognition misses or confuses people (backlight, glasses, hats, angle) | M | M | quality gate, uncertain band asks instead of guessing, rolling gallery update (≤ 10 embeddings/person), tilt toward the face, threshold tuning in 2.5.7 |
| Storing guests' faces raises privacy or legal concerns | M | M | consent before enrolment, local-only encrypted gallery, "forget me", dashboard delete, 180-day expiry, `greeter.enroll_guests: false` switch for events |
| Speakerphone echo: Pico hears itself and replies to itself | M | M | speakerphone with hardware echo cancellation; half-duplex (mic gated while speaking); barge-in by hotkey only in show mode |
| Background chatter answered in conversation mode | M | L | only while a face is in view; follow-up utterances need ≥ 2 words and STT confidence ≥ 0.5 unless a short answer is expected |
| Wrong speaker assumed when several people are present | M | L | primary-face assumption is documented; greeter addresses people by name only in greetings, not in answers |

---

## 10. Open items (non-blocking)

* Bose model (only affects troubleshooting notes).
* Exact Gemini Flash model id at build time (config only).
* NIM Nemotron model id if you enable the fallback.
* Whether you want the found photo also saved to a folder you choose.
* Greeter: confirm consent-before-remembering (D26) is what you want, vs. remembering
  automatically; your name and the wording of Pico's self-introduction
  (`self_facts.md`); which speakerphone you'll use; whether to enrol children at all
  (default: same consent flow; `greeter.enroll_guests: false` turns enrolment off).

---

## 11. Next steps after sign-off

1. You review the 4 design artifacts and the explainer; mark changes inline or tell me.
2. On approval: create the repo and start **Phase 0**, beginning with `contracts/`
   (serial; review gate), then the safety daemon test-first.
3. Capture learnings into `.cursor/skills/` as we go (see
   `picarx-embodied-agent` skill).
