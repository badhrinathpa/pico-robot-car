"""Generate docs/pico_architecture.drawio (multi-tab) from compact Python specs.

Run: python3 docs/tools/gen_drawio.py
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "pico_architecture.drawio"

S = {
    "det": "rounded=1;whiteSpace=wrap;html=1;fillColor=#e8f5e9;strokeColor=#2e7d32;",
    "llm": "rounded=1;whiteSpace=wrap;html=1;fillColor=#e3f2fd;strokeColor=#1565c0;",
    "hw": "rounded=1;whiteSpace=wrap;html=1;fillColor=#fff3e0;strokeColor=#ef6c00;",
    "cloud": "ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#f3e5f5;strokeColor=#6a1b9a;",
    "human": "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;fillColor=#fce4ec;strokeColor=#ad1457;",
    "svc": "rounded=1;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#455a64;",
    "danger": "rounded=1;whiteSpace=wrap;html=1;fillColor=#ffebee;strokeColor=#c62828;fontStyle=1;",
    "note": "shape=note;whiteSpace=wrap;html=1;size=14;fillColor=#fffde7;strokeColor=#f9a825;align=left;spacingLeft=6;",
    "zone": "rounded=1;whiteSpace=wrap;html=1;fillColor=#fafafa;strokeColor=#9e9e9e;dashed=1;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;fontStyle=1;",
    "zone_pi": "rounded=1;whiteSpace=wrap;html=1;fillColor=#fff8e1;strokeColor=#ef6c00;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;fontStyle=1;",
    "zone_air": "rounded=1;whiteSpace=wrap;html=1;fillColor=#e8eaf6;strokeColor=#283593;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;fontStyle=1;",
    "zone_k8s": "rounded=1;whiteSpace=wrap;html=1;fillColor=#e0f2f1;strokeColor=#00695c;dashed=1;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;",
    "zone_cloud": "rounded=1;whiteSpace=wrap;html=1;fillColor=#f3e5f5;strokeColor=#6a1b9a;dashed=1;verticalAlign=top;align=left;spacingLeft=8;spacingTop=4;fontStyle=1;",
    "title": "text;html=1;fontSize=20;fontStyle=1;align=left;verticalAlign=middle;",
    "text": "text;html=1;align=left;verticalAlign=top;whiteSpace=wrap;",
    "state": "rounded=1;arcSize=40;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=#37474f;",
    "start": "ellipse;html=1;fillColor=#000000;strokeColor=#000000;",
    "layer": "rounded=0;whiteSpace=wrap;html=1;align=left;spacingLeft=10;fontSize=12;",
}

EDGE = ("edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;fontSize=10;"
        "labelBackgroundColor=#ffffff;")
EDGE_DASH = EDGE + "dashed=1;"
EDGE_RED = EDGE + "strokeColor=#c62828;strokeWidth=2;fontColor=#c62828;"
EDGE_STRAIGHT = "html=1;endArrow=block;endFill=1;fontSize=10;"


def lbl(text: str) -> str:
    return escape(text.replace("\n", "<br>"), {'"': "&quot;"})


class Page:
    def __init__(self, name: str) -> None:
        self.name = name
        self.cells: list[str] = []
        self.n = 1

    def _id(self) -> str:
        self.n += 1
        return f"c{self.n}"

    def box(self, text: str, x: float, y: float, w: float, h: float, style: str = "svc") -> str:
        cid = self._id()
        st = S.get(style, style)
        self.cells.append(
            f'<mxCell id="{cid}" value="{lbl(text)}" style="{st}" vertex="1" parent="1">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
        )
        return cid

    def edge(self, src: str, tgt: str, text: str = "", style: str = EDGE, extra: str = "",
             points: list[tuple[float, float]] | None = None) -> str:
        cid = self._id()
        pts = ""
        if points:
            pts = '<Array as="points">' + "".join(
                f'<mxPoint x="{px}" y="{py}"/>' for px, py in points) + "</Array>"
        self.cells.append(
            f'<mxCell id="{cid}" value="{lbl(text)}" style="{style}{extra}" edge="1" parent="1" '
            f'source="{src}" target="{tgt}"><mxGeometry relative="1" as="geometry">{pts}'
            f"</mxGeometry></mxCell>"
        )
        return cid

    def line(self, x1: float, y1: float, x2: float, y2: float, text: str, style: str,
             points: list[tuple[float, float]] | None = None) -> None:
        cid = self._id()
        pts = ""
        if points:
            pts = '<Array as="points">' + "".join(
                f'<mxPoint x="{px}" y="{py}"/>' for px, py in points) + "</Array>"
        self.cells.append(
            f'<mxCell id="{cid}" value="{lbl(text)}" style="{style}" edge="1" parent="1">'
            f'<mxGeometry relative="1" as="geometry">'
            f'<mxPoint x="{x1}" y="{y1}" as="sourcePoint"/><mxPoint x="{x2}" y="{y2}" as="targetPoint"/>'
            f"{pts}</mxGeometry></mxCell>"
        )

    def title(self, text: str, sub: str = "") -> None:
        self.box(text, 20, 10, 1200, 34, "title")
        if sub:
            self.box(sub, 20, 44, 1300, 30, "text")

    def xml(self, idx: int) -> str:
        body = "".join(self.cells)
        return (
            f'<diagram id="p{idx}" name="{escape(self.name)}">'
            f'<mxGraphModel dx="1400" dy="900" grid="1" gridSize="10" guides="1" tooltips="1" '
            f'connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="1654" '
            f'pageHeight="1169" math="0" shadow="0"><root><mxCell id="0"/>'
            f'<mxCell id="1" parent="0"/>{body}</root></mxGraphModel></diagram>'
        )


def legend(p: Page, x: float, y: float) -> None:
    p.box("Legend", x, y, 210, 150, "zone")
    p.box("Deterministic code", x + 10, y + 28, 190, 24, "det")
    p.box("LLM agent", x + 10, y + 56, 190, 24, "llm")
    p.box("Hardware / host service", x + 10, y + 84, 190, 24, "hw")
    p.box("Safety / STOP path", x + 10, y + 112, 190, 24, "danger")


# --------------------------------------------------------------------------- sequences
def sequence(p: Page, parts: list[tuple[str, str]], steps: list[tuple], x0: float = 40,
             gap: float = 175, top: float = 90, dy: float = 38) -> None:
    """parts: [(key, label)], steps: ('m', a, b, text) | ('r', a, b, text) | ('s', a, text)
    | ('n', a, b, text) note spanning | ('f', a, b, text, nsteps) frame label."""
    xs = {k: x0 + i * gap + 70 for i, (k, _) in enumerate(parts)}
    height = 80 + dy * (len(steps) + 2)
    for k, name in parts:
        cid = p._id()
        p.cells.append(
            f'<mxCell id="{cid}" value="{lbl(name)}" style="shape=umlLifeline;perimeter=lifelinePerimeter;'
            f'whiteSpace=wrap;html=1;container=0;collapsible=0;recursiveResize=0;outlineConnect=0;size=50;'
            f'fillColor=#e3f2fd;strokeColor=#1565c0;fontStyle=1;" vertex="1" parent="1">'
            f'<mxGeometry x="{xs[k] - 70}" y="{top}" width="140" height="{height}" as="geometry"/></mxCell>'
        )
    y = top + 80
    for st in steps:
        kind = st[0]
        if kind in ("m", "r"):
            _, a, b, text = st
            style = EDGE_STRAIGHT + "verticalAlign=bottom;" + ("dashed=1;endArrow=open;" if kind == "r" else "")
            if "STOP" in text or "estop" in text.lower():
                style += "strokeColor=#c62828;fontColor=#c62828;"
            p.line(xs[a], y, xs[b], y, text, style)
        elif kind == "s":
            _, a, text = st
            p.line(xs[a], y - 6, xs[a], y + 14, text,
                   EDGE_STRAIGHT + "align=left;spacingLeft=48;verticalAlign=middle;",
                   points=[(xs[a] + 40, y - 6), (xs[a] + 40, y + 14)])
        elif kind == "n":
            _, a, b, text = st
            x1, x2 = sorted((xs[a], xs[b]))
            p.box(text, x1 - 60, y - 14, (x2 - x1) + 120, 28, "note")
        elif kind == "f":
            _, a, b, text, n = st
            x1, x2 = sorted((xs[a], xs[b]))
            p.box(text, x1 - 80, y - 18, (x2 - x1) + 160, dy * n + 8,
                  "rounded=0;html=1;fillColor=none;strokeColor=#6a1b9a;dashed=1;verticalAlign=top;"
                  "align=left;spacingLeft=6;fontStyle=2;fontColor=#6a1b9a;")
            continue
        y += dy


# --------------------------------------------------------------------------- pages
def page_context() -> Page:
    p = Page("1 System Context")
    p.title("Pico — System Context", "Who talks to whom. The office laptop only pushes code; it never reaches the robot.")
    you = p.box("You\n(Bose headphones)", 60, 330, 40, 70, "human")
    air = p.box("MacBook Air M1 8GB\nPICO BRAIN\nADK agents · voice · memory · dashboard", 300, 290, 280, 110, "zone_air")
    pi = p.box("PiCar-X · Raspberry Pi 5 8GB\nPICO BODY\nsafety daemon · MCP body server · camera", 760, 290, 300, 110, "zone_pi")
    gem = p.box("Google Gemini API\n(paid tier)\ntext + find-frames", 330, 90, 220, 120, "cloud")
    nim = p.box("NVIDIA NIM\n(optional fallback)", 600, 100, 180, 100, "cloud")
    rss = p.box("RSS feeds · Open-Meteo\nSearXNG upstreams", 60, 110, 200, 70, "svc")
    off = p.box("Office M5 Max\ndev + simulator only", 40, 560, 220, 70, "svc")
    gh = p.box("GitHub private repo\nActions CI · GHCR images", 520, 560, 240, 70, "svc")
    p.edge(you, air, "voice (Bluetooth)", extra="exitX=1;exitY=0.25;entryX=0;entryY=0.3;")
    p.edge(air, you, "speech", EDGE_DASH, extra="exitX=0;exitY=0.8;entryX=1;entryY=0.85;")
    p.edge(air, pi, "MCP + WebSocket\nTLS + token (home Wi-Fi)")
    p.edge(air, gem, "text; frames only under\nEgressGrant (faces blurred)", extra="exitX=0.5;exitY=0;")
    p.edge(air, nim, "text fallback", EDGE_DASH, extra="exitX=0.9;exitY=0;entryX=0.5;entryY=1;")
    p.edge(air, rss, "HTTP GET", extra="exitX=0.1;exitY=0;entryX=0.5;entryY=1;")
    p.edge(off, gh, "git push")
    p.edge(gh, air, "arm64 images", EDGE_DASH, extra="exitX=0.25;exitY=0;entryX=0.75;entryY=1;")
    p.edge(gh, pi, "arm64 images", EDGE_DASH, extra="exitX=0.75;exitY=0;entryX=0.3;entryY=1;")
    p.box("Never leaves home: raw audio (Air), face frames (Pi), secrets.\n"
          "Office laptop: no keys, no robot access.", 960, 560, 330, 60, "note")
    legend(p, 1120, 90)
    return p


def page_deployment() -> Page:
    p = Page("2 Deployment")
    p.title("Pico — Deployment view", "Where every process runs, how it is started, and which ports/sockets connect them.")
    # Pi
    p.box("Raspberry Pi 5 8GB — Raspberry Pi OS Bookworm 64-bit (pico.local)", 40, 90, 560, 620, "zone_pi")
    sd = p.box("pico-safety  [systemd]\nsole owner of motors, steering, pan/tilt,\nultrasonic, grayscale, battery, HAT button\n50 Hz loop · rules R1–R14 · watchdog · E-STOP latch\nExecStopPost → zero motors",
               70, 130, 500, 110, "danger")
    p.box("k3s single node — namespace pico-edge — Helm: pico-edge", 70, 270, 500, 300, "zone_k8s")
    body = p.box("body pod  (hostNetwork, privileged)\nFastAPI + MCP server  https :8443/mcp\n/ws/telemetry · /ws/events · /video.mjpeg\nPOST /estop · POST /resume (HUMAN token)",
                 100, 310, 440, 100, "svc")
    p.box("CameraHub (picamera2, 15 fps)", 100, 425, 210, 36, "hw")
    p.box("FaceWatch + face-id (YuNet, SFace)\nencrypted gallery on Pi only", 330, 425, 210, 36, "det")
    p.box("Blur (faces, fail closed)", 100, 470, 210, 36, "det")
    p.box("Motion macros (advance/turn/3-pt)", 330, 470, 210, 36, "det")
    p.box("Speaker cues (ALSA)", 100, 515, 210, 36, "hw")
    p.box("SafetyClient (hello + 250 ms heartbeat)", 330, 515, 210, 36, "det")
    hw = p.box("Robot HAT v4 · motors · servos · ultrasonic · grayscale · camera · speaker · USR button", 70, 600, 500, 60, "hw")
    p.edge(body, sd, "unix socket /run/pico/safety.sock", extra="exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    p.edge(sd, hw, "I2C / GPIO / PWM", extra="exitX=0;exitY=0.5;entryX=0;entryY=0.5;",
           points=[(52, 185), (52, 630)])

    # Air
    p.box("MacBook Air M1 8GB — macOS", 660, 90, 640, 620, "zone_air")
    voice = p.box("pico-voice  [launchd, native]\nopenWakeWord 'hey pico' · Silero VAD\nwhisper.cpp base.en (Metal) · Piper TTS\nStopSpotter → /estop · ws :8770\nprofiles: personal (Bose) · show (speakerphone)", 690, 130, 290, 110, "hw")
    oll = p.box("Ollama  [native]\nnomic-embed-text\nllama3.2:3b (offline only)\n:11434", 1000, 130, 270, 110, "hw")
    p.box("OrbStack Kubernetes — namespace pico-brain — Helm: pico-brain", 690, 270, 580, 330, "zone_k8s")
    brain = p.box("brain pod\nGoogle ADK Runner\nPreRouter · Supervisor · Skills\nGuards (callbacks) · RoutedLlm", 710, 310, 260, 110, "llm")
    dash = p.box("dashboard pod\nFastAPI :8080 (LoadBalancer→localhost)\nSTOP / Resume · video · trace", 990, 310, 260, 110, "svc")
    mem = p.box("memory-mcp pod\nSQLite + sqlite-vec\nproject_log.md (PVC 1Gi)", 710, 450, 180, 90, "svc")
    info = p.box("info-mcp pod\nRSS · Open-Meteo\nsearch", 905, 450, 160, 90, "svc")
    sx = p.box("searxng pod", 1085, 470, 150, 50, "svc")
    bose = p.box("Bose headphones (Bluetooth HFP)", 690, 630, 290, 40, "hw")
    p.edge(bose, voice, "mic / speaker", extra="exitX=0.5;exitY=0;entryX=0.1;entryY=1;",
           points=[(835, 615), (675, 615), (675, 250), (719, 250)])
    p.edge(brain, voice, "ws host.orb.internal:8770", extra="exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    p.edge(brain, mem, "MCP", extra="exitX=0.3;exitY=1;entryX=0.5;entryY=0;")
    p.edge(brain, info, "MCP", extra="exitX=0.8;exitY=1;entryX=0.5;entryY=0;")
    p.edge(info, sx, "")
    p.edge(mem, oll, "embeddings", EDGE_DASH, extra="exitX=0.5;exitY=1;entryX=1;entryY=0.5;",
           points=[(800, 580), (1285, 580), (1285, 185)])
    p.edge(brain, body, "MCP tools + WS events\nTLS + PICO_TOKEN", extra="exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    p.edge(dash, body, "POST /estop (direct)", EDGE_RED, extra="exitX=0.5;exitY=1;entryX=1;entryY=0.8;",
           points=[(1120, 435), (620, 435), (620, 390)])
    p.edge(voice, body, "POST /estop (direct)", EDGE_RED, extra="exitX=0;exitY=0.85;entryX=1;entryY=0.2;",
           points=[(620, 223), (620, 330)])
    gem = p.box("Gemini API", 1340, 330, 150, 90, "cloud")
    p.edge(brain, gem, "HTTPS", extra="exitX=0.8;exitY=0;entryX=0.5;entryY=0;",
           points=[(918, 285), (1415, 285)])
    p.box("Office M5 Max: same code in sim mode\n(docker compose: sim daemon + sim body)\n+ local Ollama gemma4 as 'primary'", 1320, 560, 300, 80, "note")
    return p


def page_where_agents_live() -> Page:
    p = Page("3 Where agents live")
    p.title("Where the agents live and how they interact",
            "All LLM agents run inside the brain pod on the Air. The Pi runs zero LLMs. Every arrow into the robot passes a deterministic gate.")
    p.box("brain pod (Air, OrbStack k8s)", 40, 90, 900, 620, "zone_air")
    inp = p.box("Inputs\nUtterance (voice WS)\nRobotEvent (body WS)", 70, 130, 170, 80, "svc")
    pre = p.box("PreRouter (deterministic)\nSTOP · good night · log · bye · forget me\nconfirm / name / consent replies\nIdentityRouter → MorningTrigger or greeter", 280, 130, 300, 80, "det")
    sup = p.box("pico_supervisor (LlmAgent)\nchooses ROUTE only · no tools", 330, 250, 220, 60, "llm")
    gr = p.box("greeter — GreeterController\n(deterministic FSM, templates)\nstarted on face_detected", 640, 140, 260, 64, "det")
    mb = p.box("morning_brief\nSequentialAgent", 70, 360, 170, 50, "det")
    ff = p.box("find_object\nFindController (deterministic FSM)", 290, 360, 220, 50, "det")
    ma = p.box("memory_agent\nLlmAgent", 560, 360, 150, 50, "llm")
    ca = p.box("chat_agent\nLlmAgent", 740, 360, 150, 50, "llm")
    p.edge(inp, pre)
    p.edge(pre, sup, "other")
    for t in (mb, ff, ma, ca):
        p.edge(sup, t, "transfer")
    p.edge(pre, gr, "face_detected", extra="exitX=1;exitY=0.5;entryX=0;entryY=0.5;")
    p.edge(gr, ca, "CONVERSE turns", EDGE_DASH, extra="exitX=0.8;exitY=1;entryX=0.5;entryY=0;")
    p.box("context_gather (ParallelAgent)\nhealth · news · weather · recap", 60, 440, 190, 60, "det")
    p.box("brief_writer (LLM)", 60, 510, 190, 30, "llm")
    p.box("ScriptValidator → Speaker", 60, 550, 190, 30, "det")
    p.box("target_parser (LLM)", 290, 440, 220, 28, "llm")
    p.box("scene_judge (LLM, vision)", 290, 474, 220, 28, "llm")
    p.box("search_strategist (LLM)", 290, 508, 220, 28, "llm")
    p.box("find_reporter (LLM)", 290, 542, 220, 28, "llm")
    guards = p.box("GUARDS (ADK callbacks, fail closed)\nbefore_model → EgressFilter · iteration cap\nbefore_tool → MotionGuard · ToolAllowlist · budgets\nafter_model → OutputValidator (Pydantic)", 560, 440, 360, 100, "danger")
    router = p.box("RoutedLlm\nGemini → NIM → Ollama 3B\ncircuit breakers · capability check", 560, 570, 360, 70, "det")
    p.box("Robot body (Pi)\nMCP tools · safety daemon", 1000, 360, 230, 70, "hw")
    p.box("memory-mcp / info-mcp", 1000, 470, 230, 50, "svc")
    p.box("Gemini / NIM / Ollama", 1000, 580, 230, 50, "cloud")
    pv = p.box("pico-voice (native)", 1000, 150, 230, 50, "hw")
    p.edge(pv, inp, "Utterance in · SpeakRequest out", EDGE, extra="exitX=0.5;exitY=0;entryX=0.5;entryY=0;",
           points=[(1115, 112), (155, 112)])
    p.line(920, 490, 1000, 395, "tool calls", EDGE_STRAIGHT)
    p.line(920, 500, 1000, 495, "", EDGE_STRAIGHT)
    p.line(920, 605, 1000, 605, "model calls", EDGE_STRAIGHT)
    p.line(890, 385, 920, 470, "", EDGE_DASH)
    p.box("Rules the planner can never break:\n• cannot move without ConfirmGrant + lease\n• cannot send images without EgressGrant\n• cannot resume an E-STOP (no such tool)\n• cannot exceed budgets (12 calls/turn, 15 moves, 180 s)\n• cannot remember a face without ConsentGrant (no LLM has identity tools)",
          960, 650, 400, 115, "note")
    return p


def page_agent_tree() -> Page:
    p = Page("4 ADK agent hierarchy")
    p.title("Google ADK agent hierarchy (planner-supervisor)", "Green = deterministic BaseAgent / Python; blue = LlmAgent with a modular prompt file.")
    root = p.box("pico_supervisor\nLlmAgent · prompts: persona.md + supervisor.md", 660, 90, 300, 60, "llm")
    mb = p.box("morning_brief\nSequentialAgent (runs children in order)", 160, 220, 300, 50, "det")
    ff = p.box("find_object\nFindController (custom BaseAgent)", 760, 220, 280, 50, "det")
    ma = p.box("memory_agent\nLlmAgent + memory-mcp", 1180, 220, 200, 50, "llm")
    ca = p.box("chat_agent\nLlmAgent + info-mcp search", 1410, 220, 220, 50, "llm")
    for t in (mb, ff, ma, ca):
        p.edge(root, t, extra="exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    cg = p.box("1. context_gather\nParallelAgent", 20, 330, 160, 50, "det")
    bw = p.box("2. brief_writer\nLlmAgent → BriefScript", 200, 330, 160, 50, "llm")
    sv = p.box("3. ScriptValidator", 380, 330, 130, 50, "det")
    sp = p.box("4. Speaker", 530, 330, 100, 50, "det")
    for t in (cg, bw, sv, sp):
        p.edge(mb, t, extra="exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    for i, n in enumerate(["HealthFetcher", "NewsFetcher", "WeatherFetcher", "ProjectRecap"]):
        c = p.box(n, 45, 400 + i * 34, 135, 28, "det")
        p.edge(cg, c, "", EDGE_DASH, extra="exitX=0;exitY=1;entryX=0;entryY=0.5;",
               points=[(30, 414 + i * 34)])
    names = [("target_parser\n→ TargetDescriptor", 700), ("scene_judge (vision)\n→ list[Detection]", 850),
             ("search_strategist\n→ SearchAction", 1000), ("find_reporter\n→ ≤2 sentences", 1150)]
    for n, x in names:
        c = p.box(n, x - 20, 330, 140, 50, "llm")
        p.edge(ff, c, extra="exitX=0.5;exitY=1;entryX=0.5;entryY=0;")
    p.box("FindController owns: phase FSM, budgets, ConfirmGrant/EgressGrant,\nmotion lease renewal, 2-of-3 voting, bearing math, fallback action",
          680, 410, 590, 50, "note")
    p.box("Every agent gets the same callbacks:\nbefore_model_callback = EgressFilter + iteration cap\nbefore_tool_callback = MotionGuard + ToolAllowlist\nafter_model_callback = OutputValidator",
          680, 480, 590, 80, "danger")
    idr = p.box("IdentityRouter (deterministic)\nface_detected → morning (owner) or greeter", 1300, 100, 300, 44, "det")
    gr = p.box("greeter\nGreeterController (custom BaseAgent)", 1300, 330, 300, 50, "det")
    p.edge(idr, gr, "not a supervisor\nsub-agent", extra="exitX=1;exitY=0.5;entryX=1;entryY=0.5;",
           points=[(1645, 122), (1645, 355)])
    p.box("templates + self_facts\n(deterministic)", 1300, 410, 145, 44, "det")
    p.box("name_extractor (LLM)\n→ NameCapture, fallback", 1455, 410, 145, 44, "llm")
    p.edge(gr, ca, "CONVERSE turns", EDGE_DASH, extra="exitX=0.6;exitY=0;entryX=0.5;entryY=1;")
    p.box("GreeterController owns: greeter FSM, NameCapture validator,\nConsentGrant / ForgetGrant via IdentityGuard, cooldowns", 1300, 470, 330, 50, "note")
    p.box("Prompt files (brain/agents/prompts/): persona · self_facts · supervisor · brief_writer · target_parser · scene_judge · search_strategist · find_reporter · name_extractor · memory · chat",
          20, 600, 1200, 40, "text")
    return p


def page_safety() -> Page:
    p = Page("5 Safety layers")
    p.title("Defence in depth + STOP paths", "Lower layers never trust upper layers. Human STOP paths bypass every LLM.")
    layers = [
        ("L4  Prompts — persona, behaviour (least trusted)", "#e3f2fd"),
        ("L3  Brain guards — ConfirmGrant, budgets, tool allowlist, action schema, EgressFilter, iteration cap", "#e8f5e9"),
        ("L2  Body server — TLS + bearer token, schema validation, rate limit, motion lease, macro expansion", "#fff3e0"),
        ("L1  Safety daemon — caps, ultrasonic stop 20 cm, cliff, max move 2 s, heartbeat + lease watchdog 1 s, latched E-STOP, battery", "#ffebee"),
        ("L0  Hardware — HAT USR button, power switch, battery BMS", "#eeeeee"),
    ]
    ids = []
    for i, (t, c) in enumerate(layers):
        ids.append(p.box(t, 60, 100 + i * 80, 760, 60, S["layer"] + f"fillColor={c};strokeColor=#616161;"))
    for a, b in zip(ids, ids[1:]):
        p.edge(a, b)
    you = p.box("You", 1200, 280, 40, 70, "human")
    dsh = p.box("Dashboard STOP  (< 300 ms)", 920, 250, 200, 44, "danger")
    vce = p.box("Voice 'Pico stop'  (< 1.5 s)", 920, 310, 200, 44, "danger")
    btn = p.box("HAT button press  (< 50 ms)", 920, 400, 200, 44, "danger")
    for t in (dsh, vce, btn):
        p.edge(you, t, "", EDGE_RED, extra="exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    p.edge(dsh, ids[2], "POST /estop", EDGE_RED, extra="exitX=0;exitY=0.5;entryX=1;entryY=0.3;")
    p.edge(vce, ids[2], "POST /estop", EDGE_RED, extra="exitX=0;exitY=0.5;entryX=1;entryY=0.8;")
    p.edge(btn, ids[3], "direct GPIO", EDGE_RED, extra="exitX=0;exitY=0.5;entryX=1;entryY=0.5;")
    p.box("E-STOP latches. Only a HUMAN can resume:\nbutton long-press · dashboard Resume · voice 'Pico resume'\n(all carry PICO_HUMAN_TOKEN, which the brain pod never has).",
          60, 520, 560, 60, "note")
    p.box("Watchdogs\n• body → daemon heartbeat every 250 ms; lost 1 s → stop, LOCKED\n• brain → lease renew every 300 ms; lost 1 s → stop\n• systemd WatchdogSec=2 → hung daemon killed, ExecStopPost zeroes motors\n• sensor fault ×3 → E-STOP (fail closed)",
          60, 600, 560, 100, "note")
    return p


def page_seq_boot() -> Page:
    p = Page("6 Seq: Boot & readiness")
    p.title("Sequence — power on to 'Pico is awake'")
    sequence(p, [("sd", "pico-safety\n(systemd)"), ("k", "k3s"), ("b", "body pod"), ("br", "brain pod\n(Air)"),
                 ("v", "pico-voice\n(Air)"), ("u", "You")], [
        ("s", "sd", "ExecStartPre: zero motors"),
        ("s", "sd", "init HAL → LOCKED"),
        ("m", "k", "b", "recreate body pod"),
        ("m", "b", "sd", "hello{v1.0}"),
        ("r", "sd", "b", "ok, LOCKED"),
        ("m", "b", "sd", "heartbeat (every 250 ms)"),
        ("r", "sd", "b", "READY"),
        ("s", "b", "/readyz = true (camera ok)"),
        ("m", "br", "b", "MCP initialize + WS subscribe (backoff)"),
        ("r", "b", "br", "event robot_ready"),
        ("m", "br", "v", "connect WS"),
        ("m", "br", "b", "play_cue('awake')"),
        ("m", "br", "v", "speak('Pico is awake.')"),
        ("m", "v", "u", "audio in headphones"),
        ("n", "br", "v", "morning trigger armed"),
    ])
    return p


def page_seq_morning() -> Page:
    p = Page("7 Seq: Morning brief")
    p.title("Sequence — face at desk → spoken morning brief → follow-up window")
    sequence(p, [("u", "You"), ("fw", "FaceWatch\n(Pi)"), ("sd", "pico-safety"), ("br", "brain\nTurnHandler"),
                 ("mb", "morning_brief"), ("mem", "memory-mcp"), ("info", "info-mcp"), ("g", "Gemini"),
                 ("v", "pico-voice")], [
        ("m", "u", "fw", "sits at desk 07:42"),
        ("s", "fw", "face in 4/5 frames"),
        ("m", "fw", "sd", "pan_tilt centre (10 Hz)"),
        ("m", "fw", "sd", "steer ±15° ×2 (wiggle)"),
        ("m", "fw", "br", "event face_detected"),
        ("s", "br", "MorningTrigger.auto ✓"),
        ("m", "br", "mb", "run morning_brief"),
        ("f", "mb", "info", "par: context_gather (5 s timeouts)", 4),
        ("m", "mb", "fw", "get_status"),
        ("m", "mb", "info", "headlines(4), weather"),
        ("m", "mb", "mem", "recent_sessions, next_steps"),
        ("r", "info", "mb", "context"),
        ("m", "mb", "g", "brief_writer(BriefContext) — text only"),
        ("r", "g", "mb", "BriefScript JSON"),
        ("s", "mb", "validate ≤230 words, plain"),
        ("m", "mb", "v", "speak(script, follow_up)"),
        ("m", "v", "u", "~90 s brief"),
        ("m", "mb", "mem", "record_brief(today,'face')"),
        ("n", "v", "u", "10 s follow-up window: 'find my red mug' / 'tell me more…' / 'log session…'"),
    ], gap=150)
    return p


def page_seq_find() -> Page:
    p = Page("8 Seq: Fetch & Find")
    p.title("Sequence — 'find my red mug': confirm, grants, scan → decide → move, verify, report")
    sequence(p, [("u", "You"), ("v", "pico-voice"), ("fc", "FindController"), ("g", "Gemini"),
                 ("gd", "Guards\n(Egress/Motion)"), ("b", "body MCP"), ("sd", "pico-safety"), ("d", "dashboard")], [
        ("m", "u", "v", "'find my red mug'"),
        ("m", "v", "fc", "Utterance → supervisor → find_object"),
        ("m", "fc", "g", "target_parser"),
        ("r", "g", "fc", "{mug, [red]}"),
        ("m", "fc", "v", "speak('Drive around up to 3 min. Okay?')"),
        ("m", "u", "v", "'yes'"),
        ("m", "v", "fc", "CONFIRM_YES → ConfirmGrant"),
        ("s", "fc", "issue EgressGrant (210 s)"),
        ("m", "fc", "b", "open_motion_lease (renew 300 ms)"),
        ("f", "fc", "sd", "loop until found / 180 s / 15 moves / STOP", 9),
        ("m", "fc", "b", "scan(pan -60..60)"),
        ("m", "b", "sd", "pan_tilt ×5"),
        ("r", "b", "fc", "5 frames (faces blurred)"),
        ("m", "fc", "gd", "scene_judge request (images)"),
        ("m", "gd", "g", "EgressFilter ✓ → send"),
        ("r", "g", "fc", "detections / or strategist SearchAction"),
        ("m", "fc", "gd", "MotionGuard(turn_left 90)"),
        ("m", "fc", "b", "turn(left,90,lease)"),
        ("m", "b", "sd", "arc segments ≤2 s (R1–R8)"),
        ("s", "fc", "candidate conf ≥ 0.60 → approach_bearing"),
        ("s", "fc", "VERIFY 3 looks: ≥2 present, conf ≥ 0.75"),
        ("m", "fc", "b", "close lease, play_cue('found')"),
        ("s", "fc", "revoke EgressGrant"),
        ("m", "fc", "g", "find_reporter (text only)"),
        ("m", "fc", "v", "speak('Found it! Beside the couch.')"),
        ("m", "fc", "d", "found card + photo (local)"),
    ], gap=160)
    return p


R, L, T, B = "exitX=1;exitY={};", "exitX=0;exitY={};", "exitX={};exitY=0;", "exitX={};exitY=1;"
ER, EL, ET, EB = "entryX=1;entryY={};", "entryX=0;entryY={};", "entryX={};entryY=0;", "entryX={};entryY=1;"


def _fsm(p: Page, states: dict[str, tuple[float, float, str]], edges: list[tuple]) -> None:
    """edges: (a, b, label, extra_style, points|None)."""
    ids = {}
    for k, (x, y, style) in states.items():
        if k == "*":
            ids[k] = p.box("", x, y, 26, 26, "start")
        else:
            ids[k] = p.box(k, x, y, 150, 46, style)
    for a, b, t, extra, pts in edges:
        p.edge(ids[a], ids[b], t, EDGE_RED if b in ("ESTOP", "ABORTED") else EDGE, extra=extra, points=pts)


def page_find_fsm() -> Page:
    p = Page("9 Find state machine")
    p.title("FindController state machine (deterministic)",
            "Every state checks budgets (180 s, 15 moves, 40 model calls) and aborts on E-STOP / battery low / user STOP / lease loss / 2 consecutive failures.")
    st = "state"
    _fsm(p, {
        "*": (60, 140, ""), "PARSE": (120, 130, st), "CONFIRM": (380, 130, st), "SCAN": (660, 130, st),
        "APPROACH": (960, 130, st), "ABORTED": (120, 330, "danger"), "MOVE": (380, 330, st),
        "DECIDE": (660, 330, st), "VERIFY": (960, 330, st), "FOUND": (1240, 330, "det"),
        "NOT_FOUND": (660, 540, "svc"),
    }, [
        ("*", "PARSE", "", "", None),
        ("PARSE", "CONFIRM", "TargetDescriptor ok", R.format(0.5) + EL.format(0.5), None),
        ("PARSE", "ABORTED", "invalid ×2", B.format(0.3) + ET.format(0.3), None),
        ("CONFIRM", "SCAN", "'yes' → grants + lease", R.format(0.5) + EL.format(0.5), None),
        ("CONFIRM", "ABORTED", "'no' / 10 s / offline", B.format(0.15) + ET.format(0.8), [(402, 260), (240, 260)]),
        ("SCAN", "APPROACH", "conf ≥ 0.60", R.format(0.5) + EL.format(0.5), None),
        ("SCAN", "DECIDE", "no candidate", B.format(0.5) + ET.format(0.5), None),
        ("DECIDE", "MOVE", "passes MotionGuard", L.format(0.3) + ER.format(0.3), None),
        ("MOVE", "SCAN", "completed / clamped", T.format(0.5) + EB.format(0.15), [(455, 230), (682, 230)]),
        ("MOVE", "DECIDE", "refused (obstacle)", R.format(0.75) + EL.format(0.75), None),
        ("DECIDE", "NOT_FOUND", "give_up / budget", B.format(0.6) + ET.format(0.6), None),
        ("DECIDE", "ABORTED", "4 guard rejections", B.format(0.2) + EB.format(0.5), [(690, 460), (195, 460)]),
        ("APPROACH", "VERIFY", "near", B.format(0.5) + ET.format(0.5), None),
        ("VERIFY", "FOUND", "≥2/3 ∧ conf ≥ 0.75", R.format(0.5) + EL.format(0.5), None),
        ("VERIFY", "DECIDE", "failed → blacklist bearing", L.format(0.5) + ER.format(0.5), None),
    ])
    p.box("LLM calls happen only inside PARSE (target_parser), SCAN/VERIFY (scene_judge),\nDECIDE (search_strategist) and the final report. Transitions are Python.",
          900, 520, 430, 50, "note")
    return p


def page_safety_fsm() -> Page:
    p = Page("10 Safety daemon FSM")
    p.title("pico-safety state machine", "PAN_TILT/STEER allowed in READY without lease. DRIVE/ARC need a valid lease. Only a human clears ESTOP.")
    _fsm(p, {
        "*": (50, 150, ""), "BOOT": (100, 140, "state"), "LOCKED": (360, 140, "state"), "READY": (680, 140, "det"),
        "MOVING": (1000, 140, "state"), "ESTOP": (680, 380, "danger"), "SHUTTING_DOWN": (360, 560, "svc"),
    }, [
        ("*", "BOOT", "", "", None),
        ("BOOT", "LOCKED", "HAL ok, motors 0", R.format(0.5) + EL.format(0.5), None),
        ("BOOT", "ESTOP", "HAL init fails", B.format(0.5) + EL.format(0.5), [(175, 403)]),
        ("LOCKED", "READY", "body hello + heartbeat", R.format(0.3) + EL.format(0.3), None),
        ("READY", "LOCKED", "heartbeat lost 1 s", L.format(0.75) + ER.format(0.75), None),
        ("READY", "MOVING", "DRIVE/ARC + valid lease", R.format(0.3) + EL.format(0.3), None),
        ("MOVING", "READY", "done / STOP / lease expired", L.format(0.75) + ER.format(0.75), None),
        ("MOVING", "ESTOP", "obstacle < 20 cm · cliff\nsensor fault · button", B.format(0.5) + ER.format(0.5), [(1075, 403)]),
        ("READY", "ESTOP", "estop", B.format(0.3) + ET.format(0.3), None),
        ("ESTOP", "READY", "HUMAN resume ∧ sensors ok", T.format(0.7) + EB.format(0.7), None),
        ("READY", "SHUTTING_DOWN", "prepare_shutdown /\nbattery < 6.6 V", B.format(0.05) + ET.format(0.8),
         [(688, 320), (480, 320)]),
        ("LOCKED", "SHUTTING_DOWN", "battery critical", B.format(0.5) + ET.format(0.4), None),
        ("ESTOP", "SHUTTING_DOWN", "battery critical", B.format(0.5) + ER.format(0.5), [(755, 583)]),
    ])
    return p


def page_seq_stop_shutdown() -> Page:
    p = Page("11 Seq: STOP, watchdog, good night")
    p.title("Sequences — STOP paths, brain loss mid-drive, 'Pico, good night'")
    sequence(p, [("u", "You"), ("v", "pico-voice"), ("d", "dashboard"), ("br", "brain"), ("b", "body pod"),
                 ("sd", "pico-safety")], [
        ("f", "u", "sd", "A. STOP (any of three paths, no LLM)", 5),
        ("m", "u", "sd", "HAT button → ESTOP (<50 ms)"),
        ("m", "d", "b", "POST /estop (<300 ms)"),
        ("m", "v", "b", "'Pico stop' → POST /estop (<1.5 s)"),
        ("m", "b", "sd", "estop → motors 0, latched"),
        ("r", "b", "br", "event estop → abort skill, revoke grants"),
        ("f", "br", "sd", "B. Brain loss mid-drive", 3),
        ("m", "br", "b", "renew lease (t=0)  … then Air sleeps / Wi-Fi drops"),
        ("s", "sd", "t=1.0 s lease expired → motors 0"),
        ("r", "sd", "b", "MotionResult interrupted(lease_expired)"),
        ("f", "u", "sd", "C. Good night", 6),
        ("m", "u", "v", "'Hey Pico, good night'"),
        ("m", "v", "u", "'Shut me down for the night?' → 'yes'"),
        ("m", "br", "b", "prepare_shutdown"),
        ("m", "b", "sd", "prepare_shutdown → motors 0, servos centre"),
        ("s", "b", "cue + 'switch me off when the light stops'"),
        ("s", "sd", "after 5 s: systemctl poweroff"),
    ], gap=190)
    return p


def page_greeter_fsm() -> Page:
    p = Page("13 Greeter state machine")
    p.title("GreeterController state machine (deterministic)",
            "Started by IdentityRouter on face_detected. Greetings are templates (no LLM); only CONVERSE answers and the name_extractor fallback use an LLM.")
    st = "state"
    _fsm(p, {
        "*": (60, 140, ""), "IDLE": (120, 130, st), "GREET": (380, 130, st), "INTRODUCE": (660, 130, st),
        "CONVERSE": (380, 330, "det"), "ASK_NAME": (660, 330, st), "CONSENT": (960, 330, st),
        "FAREWELL": (120, 540, "svc"), "ENROLL": (960, 540, st),
    }, [
        ("*", "IDLE", "", "", None),
        ("IDLE", "GREET", "on_face (primary, enabled,\nnot in cooldown)", R.format(0.5) + EL.format(0.5), None),
        ("GREET", "INTRODUCE", "UNKNOWN", R.format(0.5) + EL.format(0.5), None),
        ("GREET", "CONVERSE", "KNOWN →\nnamed hi", B.format(0.5) + ET.format(0.5), None),
        ("GREET", "ASK_NAME", "UNCERTAIN → ask name", B.format(0.9) + ET.format(0.2),
         [(515, 260), (690, 260)]),
        ("INTRODUCE", "ASK_NAME", "intro +\n'what's your name?'", B.format(0.6) + ET.format(0.6), None),
        ("ASK_NAME", "CONSENT", "new valid name", R.format(0.5) + EL.format(0.5), None),
        ("ASK_NAME", "CONVERSE", "merged (known) /\nno name ×2 / no quality", L.format(0.5) + ER.format(0.5), None),
        ("CONSENT", "ENROLL", "'yes' → ConsentGrant", B.format(0.5) + ET.format(0.5), None),
        ("CONSENT", "CONVERSE", "'no' / 10 s silence → 'I won't remember'", T.format(0.5) + ET.format(0.8),
         [(1035, 300), (500, 300)]),
        ("ENROLL", "CONVERSE", "enrolled / merged / failed (spoken outcome)", L.format(0.5) + EB.format(0.7),
         [(485, 563)]),
        ("CONVERSE", "FAREWELL", "'bye' /\nno face + no speech 30 s", L.format(0.5) + ET.format(0.8), [(240, 353)]),
        ("FAREWELL", "IDLE", "'Bye Sam!'\n+ cooldown", T.format(0.2) + EB.format(0.2), None),
    ])
    p.box("Any state: E-STOP / shutdown → IDLE (silent).\n"
          "Find or brief requested in CONVERSE → greeter suspended; resumes in CONVERSE if the face is still there.\n"
          "ASK_NAME re-asks once. CONVERSE loops: utterance → chat_agent or supervisor; each reply re-opens a 20 s window.",
          1150, 120, 440, 110, "note")
    p.box("No LLM in GREET / INTRODUCE / CONSENT / ENROLL / FAREWELL (templates, < 2.5 s to first word).\n"
          "enroll_face passes IdentityGuard only with a valid ConsentGrant (same track, name, utterance; 30 s TTL).",
          1150, 540, 440, 80, "danger")
    p.box("Pi match bands (SFace cosine): KNOWN ≥ 0.45 and ≥ 0.05 ahead of runner-up · UNCERTAIN 0.30–0.45 · UNKNOWN < 0.30.\n"
          "Only KNOWN sends a name; embeddings and face pixels never leave the Pi.",
          120, 650, 900, 50, "note")
    return p


def page_seq_greet_new() -> Page:
    p = Page("14 Seq: Greet a new person")
    p.title("Sequence — power on, meet a stranger, remember them (with consent)")
    sequence(p, [("u", "Guest (Sam)"), ("fw", "FaceWatch +\nFaceRecognizer (Pi)"), ("sd", "pico-safety"),
                 ("ir", "IdentityRouter"), ("gc", "Greeter\nController"), ("ig", "IdentityGuard"),
                 ("v", "pico-voice\n(show profile)")], [
        ("n", "fw", "gc", "robot_ready → FaceWatch running (idle look-around until a face appears)"),
        ("m", "u", "fw", "stands in front of Pico"),
        ("s", "fw", "track 7 stable (4/5 frames, primary)"),
        ("m", "fw", "sd", "pan_tilt centre + steer wiggle"),
        ("s", "fw", "3 quality crops → SFace → best 0.12 → UNKNOWN"),
        ("m", "fw", "ir", "face_detected{track 7, unknown}"),
        ("m", "ir", "gc", "on_face (not owner → greeter)"),
        ("m", "gc", "v", "speak(hi + intro + 'what's your name?')"),
        ("m", "v", "u", "audio from speakerphone"),
        ("m", "u", "v", "'I'm Sam'"),
        ("m", "v", "gc", "Utterance → NameCapture → 'Sam' ✓"),
        ("m", "gc", "v", "speak('Can I remember your face…?')"),
        ("m", "u", "v", "'sure'"),
        ("m", "v", "gc", "PreRouter CONSENT_YES → ConsentGrant"),
        ("m", "gc", "ig", "enroll_face(7, 'Sam', utt)"),
        ("s", "ig", "grant ✓ same track / name / utterance"),
        ("m", "ig", "fw", "enroll_face (MCP)"),
        ("s", "fw", "5 embeddings → AES-GCM → gallery.db"),
        ("r", "fw", "gc", "EnrollResult(enrolled, Sam)"),
        ("m", "gc", "v", "speak('Got it, Sam! …', follow_up 20 s)"),
        ("n", "u", "v", "CONVERSE: no wake word needed while Sam is in view"),
    ], gap=185)
    return p


def page_seq_greet_known() -> Page:
    p = Page("15 Seq: Returning person + Q&A")
    p.title("Sequence — returning person greeted by name, questions answered, goodbye")
    sequence(p, [("u", "Sam"), ("fw", "FaceWatch +\nFaceRecognizer (Pi)"), ("gc", "Greeter\nController"),
                 ("ch", "chat_agent"), ("g", "Gemini"), ("v", "pico-voice")], [
        ("m", "u", "fw", "walks up next day"),
        ("s", "fw", "SFace: Sam 0.61, runner-up 0.20 → KNOWN"),
        ("m", "fw", "gc", "face_detected{known, 'Sam', seen 2×}"),
        ("m", "gc", "v", "speak('Hi Sam! Good to see you again.')"),
        ("m", "u", "v", "'What can you do?'"),
        ("m", "v", "gc", "Utterance (follow-up window)"),
        ("m", "gc", "ch", "question + person{Sam, met 2×} + history"),
        ("m", "ch", "g", "persona + self_facts + chat [text only]"),
        ("r", "g", "ch", "answer"),
        ("r", "ch", "gc", "≤ 3 sentences, plain (validated)"),
        ("m", "gc", "v", "speak(answer, follow_up 20 s)"),
        ("m", "u", "v", "'How far away is the moon?'"),
        ("m", "gc", "ch", "question (+ info.search if needed)"),
        ("m", "gc", "v", "speak(answer, follow_up 20 s)"),
        ("m", "u", "v", "'Okay, bye Pico'"),
        ("m", "v", "gc", "PreRouter FAREWELL"),
        ("m", "gc", "v", "speak('See you later, Sam!')"),
        ("s", "gc", "cooldown[Sam] = now → IDLE"),
    ], gap=200)
    return p


def page_cicd() -> Page:
    p = Page("12 Dev & CI/CD")
    p.title("Development and delivery workflow")
    dev = p.box("Office M5 Max\ncode + simulator\n(docker compose sim daemon/body\n+ Ollama gemma4 'primary')", 40, 120, 250, 100, "svc")
    gh = p.box("GitHub (private)\nPR / main / tags", 350, 135, 200, 70, "svc")
    ci = p.box("ci.yml\nruff · black · mypy --strict · pytest ≥85%\nradon A · import-linter · gitleaks\ncontract snapshot · sim e2e · adk eval", 610, 110, 300, 120, "det")
    img = p.box("images.yml\nbuildx linux/arm64 → GHCR\npico-body · pico-brain · dashboard\nmemory-mcp · info-mcp", 970, 110, 270, 120, "det")
    air = p.box("Air: helm upgrade pico-brain", 970, 300, 270, 50, "zone_air")
    pi = p.box("Pi: helm upgrade pico-edge\n(safety daemon: install-pi.sh, versioned separately)", 970, 380, 270, 60, "zone_pi")
    argo = p.box("Phase 5: Argo CD on each cluster\nwatches deploy/ (GitOps)", 610, 330, 300, 60, "note")
    p.edge(dev, gh, "push")
    p.edge(gh, ci)
    p.edge(ci, img, "on tag vX.Y.Z")
    p.edge(img, air)
    p.edge(img, pi)
    p.edge(argo, air, "", EDGE_DASH)
    p.edge(argo, pi, "", EDGE_DASH)
    return p


def main() -> None:
    pages = [page_context(), page_deployment(), page_where_agents_live(), page_agent_tree(), page_safety(),
             page_seq_boot(), page_seq_morning(), page_seq_find(), page_find_fsm(), page_safety_fsm(),
             page_seq_stop_shutdown(), page_cicd(), page_greeter_fsm(), page_seq_greet_new(),
             page_seq_greet_known()]
    xml = '<mxfile host="pico-gen" version="24.0.0">' + "".join(p.xml(i) for i, p in enumerate(pages)) + "</mxfile>"
    OUT.write_text(xml, encoding="utf-8")
    print(f"wrote {OUT} ({len(pages)} tabs)")


if __name__ == "__main__":
    main()
