import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BrainCircuit,
  Clock,
  Droplets,
  Expand,
  FlaskConical,
  Leaf,
  Minimize2,
  Play,
  ShieldAlert,
  Sprout,
  Users,
} from "lucide-react";
import { BotStateSnapshot } from "../types";
import { api, assetUrl } from "../services/api";
import {
  Action,
  Badge,
  Camera,
  Card,
  human,
  Metric,
  Notice,
  Notify,
  pct,
  SectionTitle,
  useData,
} from "../ui";
import { Architecture } from "./About";

interface SlideDef {
  id: string;
  title: string;
  durationSec: number;
}

const ALL_SLIDES: SlideDef[] = [
  { id: "intro", title: "1. AgroBot introduction", durationSec: 20 },
  { id: "problem", title: "2. Agricultural problem", durationSec: 25 },
  { id: "solution", title: "3. Proposed solution", durationSec: 25 },
  { id: "architecture", title: "4. System architecture", durationSec: 30 },
  { id: "rover", title: "5. Rover control demo", durationSec: 30 },
  { id: "scanner", title: "6. AI crop inspection demo", durationSec: 30 },
  { id: "spray", title: "7. Water-spray simulation", durationSec: 25 },
  { id: "results", title: "8. Verified research results", durationSec: 35 },
  { id: "innovation", title: "9. Technical innovation", durationSec: 25 },
  { id: "limitations", title: "10. Current limitations", durationSec: 20 },
  { id: "roadmap", title: "11. Future roadmap", durationSec: 20 },
  { id: "team", title: "12. Team & mentor details", durationSec: 15 },
];

const QUICK_INDICES = [0, 1, 3, 4, 5, 7, 10, 11]; // ~90s express track

export function Presentation({
  state,
  notify,
  onNavigate,
  full,
  setFull,
}: {
  state: BotStateSnapshot;
  notify: Notify;
  onNavigate: (page: string) => void;
  full: boolean;
  setFull: (flag: boolean) => void;
}) {
  const [track, setTrack] = useState<"5m" | "90s">("5m");
  const [pos, setPos] = useState(0);
  const [demoSampleResult, setDemoSampleResult] = useState<{
    condition: string;
    confidence: number;
    latency: number;
  } | null>(null);
  const { data } = useData(api.getModels);
  const [team, setTeam] = useState(
    () => localStorage.getItem("agrobot_team") || "",
  );
  const [mentor, setMentor] = useState(
    () => localStorage.getItem("agrobot_mentor") || "",
  );

  const activeIndices =
    track === "90s" ? QUICK_INDICES : ALL_SLIDES.map((_, i) => i);
  const safePos = Math.min(pos, activeIndices.length - 1);
  const slideIdx = activeIndices[safePos];
  const current = ALL_SLIDES[slideIdx];
  const progressPct = Math.round(((safePos + 1) / activeIndices.length) * 100);

  const toggle = useCallback(async () => {
    try {
      if (!full) {
        await document.documentElement.requestFullscreen?.();
        setFull(true);
      } else {
        if (document.fullscreenElement) await document.exitFullscreen();
        setFull(false);
      }
    } catch {
      setFull(!full);
    }
  }, [full, setFull]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      )
        return;
      if (e.key === "ArrowRight") {
        e.preventDefault();
        setPos((p) => Math.min(activeIndices.length - 1, p + 1));
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        setPos((p) => Math.max(0, p - 1));
      } else if (e.key.toLowerCase() === "f") {
        e.preventDefault();
        void toggle();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activeIndices.length, toggle]);

  return (
    <div className="presentation">
      <SectionTitle
        title="Evaluator Presentation"
        description={`${current.title} · Slide ${safePos + 1} / ${activeIndices.length} · Keys: ← → navigate, F fullscreen`}
        actions={
          <>
            <div className="inline-actions">
              <button
                type="button"
                className={
                  "button " + (track === "90s" ? "primary" : "secondary")
                }
                onClick={() => {
                  setTrack("90s");
                  setPos(0);
                }}
              >
                <Clock size={14} /> 90s Quick Demo
              </button>
              <button
                type="button"
                className={
                  "button " + (track === "5m" ? "primary" : "secondary")
                }
                onClick={() => {
                  setTrack("5m");
                  setPos(0);
                }}
              >
                <Clock size={14} /> 5m Full Demo
              </button>
            </div>
            <Badge tone={state.simulation_mode ? "warn" : "good"}>
              {state.simulation_mode
                ? "Laptop simulation"
                : "Hardware connection"}
            </Badge>
            <Action variant="danger" notify={notify} onClick={api.triggerEstop}>
              <ShieldAlert size={14} /> E-STOP
            </Action>
            <button className="button secondary" onClick={toggle}>
              {full ? <Minimize2 size={16} /> : <Expand size={16} />}{" "}
              {full ? "Exit fullscreen" : "Fullscreen"}
            </button>
          </>
        }
      />

      <div className="presentation-progress" aria-label="Presentation progress">
        <i style={{ width: progressPct + "%" }} />
      </div>

      <Card>
        {slideIdx === 0 && (
          <div className="presentation-hero">
            <div className="tagline">
              <Sprout size={20} /> BIRAC E-YUVA Fellowship Evaluation
            </div>
            <h1>AgroBot OS 2.1</h1>
            <p>
              An offline-first precision agricultural rover platform combining
              on-device maize disease screening, supervised differential-drive
              mobility, and bounded water-only spot spraying.
            </p>
            <div className="grid three mt" style={{ textAlign: "left" }}>
              <Metric
                label="Edge AI"
                value="MobileNetV2 INT8"
                detail="2.75 MB ONNX · offline"
              />
              <Metric
                label="Safety MCU"
                value="ESP32 Watchdog"
                detail="1.2s timeout · E-stop latch"
              />
              <Metric
                label="Evaluator mode"
                value="100% Offline"
                detail="Zero cloud or internet required"
              />
            </div>
            <div className="inline-actions mt">
              <button className="button primary" onClick={() => setPos(1)}>
                Begin presentation <ArrowRight size={16} />
              </button>
              <button
                className="button secondary"
                onClick={() => onNavigate("overview")}
              >
                Open command centre
              </button>
            </div>
          </div>
        )}

        {slideIdx === 1 && (
          <>
            <h1>Agricultural problem</h1>
            <div className="grid two mt">
              <div className="stack">
                <p>
                  Smallholder and mid-scale maize farms face recurring yield loss
                  from foliar diseases (Common Rust, Leaf Blight, Leaf Spot,
                  Maize Streak Virus) and pests (Fall Armyworm, Grasshopper,
                  Leaf Beetle).
                </p>
                <ul className="presentation-list">
                  <li>
                    Manual field scouting is slow, labor-intensive, and often
                    detects outbreaks after rapid spread.
                  </li>
                  <li>
                    Blanket chemical spraying wastes inputs, increases farmer
                    cost, and harms soil and water ecosystems.
                  </li>
                  <li>
                    Cloud-dependent AI apps fail in rural fields with poor or
                    intermittent cellular connectivity.
                  </li>
                </ul>
              </div>
              <Card title="Target impact">
                <div className="label-value">
                  Primary crop <strong>Maize (Zea mays)</strong>
                </div>
                <div className="label-value">
                  Target classes <strong>8 (7 disorders + Healthy)</strong>
                </div>
                <div className="label-value">
                  Connectivity needed <strong>None (local Wi-Fi / USB)</strong>
                </div>
              </Card>
            </div>
          </>
        )}

        {slideIdx === 2 && (
          <>
            <h1>Proposed solution</h1>
            <p>
              AgroBot separates high-level AI &amp; operator supervision
              (Raspberry Pi 5) from real-time actuator &amp; safety control
              (ESP32), creating a low-cost, modular platform.
            </p>
            <div className="grid three mt">
              <Card title="1. Supervised mobility">
                <p>
                  Manual joystick/keyboard drive, timed mission routes, and
                  experimental vision row-guidance with strict operator lease.
                </p>
              </Card>
              <Card title="2. On-device AI screening">
                <p>
                  Dual-head INT8 ONNX classifier screens close-up maize leaves,
                  rejects non-maize inputs, and flags uncertain cases.
                </p>
              </Card>
              <Card title="3. Bounded spot spray">
                <p>
                  Water-only demonstration pump with software duration limits,
                  E-stop interlocks, and full SQLite audit logging.
                </p>
              </Card>
            </div>
          </>
        )}

        {slideIdx === 3 && (
          <>
            <h1>Interactive system architecture</h1>
            <p style={{ marginBottom: 12 }}>
              Clear separation between implemented, software-tested edge
              components and hardware stages pending physical bench acceptance.
            </p>
            <Architecture />
          </>
        )}

        {slideIdx === 4 && (
          <>
            <h1>Rover control demonstration</h1>
            <div className="grid main-grid mt">
              <Camera state={state} />
              <div className="stack">
                <p>
                  Deterministic agricultural field simulation responds live to
                  differential left/right PWM commands, lighting, and E-stop
                  latches.
                </p>
                <div className="label-value">
                  Left / Right PWM
                  <strong>
                    {state.esp32.left_speed}% / {state.esp32.right_speed}%
                  </strong>
                </div>
                <div className="label-value">
                  Watchdog &amp; E-stop
                  <strong>
                    {state.safety.estop_latched ? "LATCHED" : "Armed & Clear"}
                  </strong>
                </div>
                <div className="inline-actions">
                  <button
                    className="button primary"
                    onClick={() => onNavigate("rover")}
                  >
                    <Play size={16} /> Open Rover Control
                  </button>
                  <button
                    className="button secondary"
                    onClick={() => onNavigate("missions")}
                  >
                    Open Missions
                  </button>
                </div>
              </div>
            </div>
          </>
        )}

        {slideIdx === 5 && (
          <>
            <h1>AI crop inspection demonstration</h1>
            <p>
              Run real local ONNX Runtime inference on a held-out maize dataset
              image right from this slide, or open the full AI Crop Scanner.
            </p>
            <div className="grid three mt">
              {data?.dataset.classes.slice(0, 3).map((c: any) => (
                <div key={c.name} className="stack">
                  <img
                    className="library-img"
                    src={assetUrl(c.image)}
                    alt={c.name}
                  />
                  <Action
                    variant="secondary"
                    notify={notify}
                    onClick={async () => {
                      const resp = await fetch(assetUrl(c.image));
                      const blob = await resp.blob();
                      const res = await api.inspectUpload(
                        new File([blob], c.name + ".jpg", {
                          type: "image/jpeg",
                        }),
                      );
                      setDemoSampleResult({
                        condition: res.condition || res.status,
                        confidence: res.confidence || 0,
                        latency: res.latency_ms || 0,
                      });
                    }}
                  >
                    <Leaf size={14} /> Test {human(c.name)}
                  </Action>
                </div>
              ))}
            </div>
            {demoSampleResult && (
              <div className="notice mt">
                Result: <strong>{human(demoSampleResult.condition)}</strong> ·
                Confidence: <strong>{pct(demoSampleResult.confidence)}</strong>{" "}
                · Latency: <strong>{demoSampleResult.latency} ms</strong>
              </div>
            )}
            <div className="inline-actions mt">
              <button
                className="button primary"
                onClick={() => onNavigate("scanner")}
              >
                Open AI Crop Scanner
              </button>
            </div>
          </>
        )}

        {slideIdx === 6 && (
          <>
            <h1>Water-spray simulation</h1>
            <div className="grid two mt">
              <Camera state={state} />
              <div className="stack">
                <p>
                  Spraying is strictly water-only for demonstration, gated by
                  manual/AI interlocks, maximum duration limits (4.0s), and
                  instant E-stop cutoff.
                </p>
                <div className="label-value">
                  Spray status
                  <strong>
                    {state.spray.active ? "SIMULATED SPRAY ACTIVE" : "Idle"}
                  </strong>
                </div>
                <div className="label-value">
                  Physical pump output
                  <strong>
                    {state.spray.physical_output_enabled
                      ? "Hardware enabled"
                      : "Disabled (Simulation)"}
                  </strong>
                </div>
                <div className="inline-actions">
                  <Action
                    variant="primary"
                    notify={notify}
                    onClick={() => api.setPump(true, 2)}
                    success="Simulated 2s water spray triggered"
                  >
                    <Droplets size={15} /> Trigger 2s sim spray
                  </Action>
                  <button
                    className="button secondary"
                    onClick={() => onNavigate("spray")}
                  >
                    Open Smart Spraying
                  </button>
                </div>
              </div>
            </div>
          </>
        )}

        {slideIdx === 7 && (
          <>
            <h1>Verified research results</h1>
            {data ? (
              <>
                <div className="grid four mt">
                  <Metric
                    label="Dataset"
                    value={data.dataset.total.toLocaleString()}
                    detail="8 classes · 732 held-out"
                    icon={<Leaf size={18} />}
                  />
                  <Metric
                    label="Original FP32"
                    value={data.original.accuracy + "%"}
                    detail="Baseline held-out accuracy"
                    icon={<BrainCircuit size={18} />}
                  />
                  <Metric
                    label="INT8 quantized"
                    value={data.int8.accuracy + "%"}
                    detail="69.19% size reduction (2.75 MB)"
                    icon={<BrainCircuit size={18} />}
                  />
                  <Metric
                    label="With 65% gate"
                    value="93.49%"
                    detail="Accepted accuracy · 94.40% coverage"
                    icon={<BrainCircuit size={18} />}
                  />
                </div>
                <div className="grid two mt">
                  <img
                    className="model-image"
                    alt="Original confusion matrix"
                    src={assetUrl(data.original.confusion_matrix)}
                  />
                  <img
                    className="model-image"
                    alt="INT8 confusion matrix"
                    src={assetUrl(data.int8.confusion_matrix)}
                  />
                </div>
                <button
                  className="button secondary mt"
                  onClick={() => onNavigate("models")}
                >
                  Open AI Model Centre
                </button>
              </>
            ) : (
              <Notice>Evaluation artifacts are loading.</Notice>
            )}
          </>
        )}

        {slideIdx === 8 && (
          <>
            <h1>Technical innovation</h1>
            <div className="grid two mt">
              <Card title="Dual-head INT8 MobileNetV2">
                <p>
                  Combines 8-class disorder classification with an explicit
                  maize-leaf presence head and configurable confidence rejection,
                  preventing false positives on non-crop objects.
                </p>
              </Card>
              <Card title="Fail-safe split architecture">
                <p>
                  Browser operator lease (400ms heartbeat) + FastAPI priority
                  motion queue + ESP32 1.2s hardware watchdog and latched E-stop.
                </p>
              </Card>
              <Card title="69.19% model compression">
                <p>
                  Dynamic/static INT8 ONNX quantization reduces model footprint
                  from 8.92 MB to 2.75 MB while retaining 91.67% held-out
                  accuracy.
                </p>
              </Card>
              <Card title="Provenance-aware logging">
                <p>
                  Every inspection, mission, and alert records whether it came
                  from simulation or physical hardware for auditability.
                </p>
              </Card>
            </div>
          </>
        )}

        {slideIdx === 9 && (
          <>
            <h1>Current limitations</h1>
            <ul className="presentation-list mt">
              <li>
                Physical Raspberry Pi 5, ESP32, motor driver, and relay bench
                acceptance tests are pending hardware assembly.
              </li>
              <li>
                INT8 inference speed is benchmarked on a Windows CPU; Raspberry
                Pi 5 latency must be measured on actual hardware.
              </li>
              <li>
                Rare dataset classes contain 15 test images each; broader
                field lighting and cultivar validation are needed.
              </li>
              <li>
                No ultrasonic/LiDAR obstacle avoidance, wheel encoders, or GPS
                are integrated in V2.1.
              </li>
            </ul>
            <Notice>
              Generated simulation visuals are for evaluator demonstration only
              and are never treated as field-validated evidence.
            </Notice>
          </>
        )}

        {slideIdx === 10 && (
          <>
            <h1>Future roadmap</h1>
            <div className="grid two mt">
              <Card title="Phase A · Hardware bench validation">
                <p>
                  Verify ESP32 UART link, motor stall currents, driver thermal
                  margins, relay polarity, and physical E-stop cutoff.
                </p>
              </Card>
              <Card title="Phase B · Pi 5 & field camera benchmarking">
                <p>
                  Measure on-device Pi 5 INT8 latency, thermal throttling, and
                  outdoor daylight exposure under canopy.
                </p>
              </Card>
              <Card title="Phase C · Sensor & autonomy expansion">
                <p>
                  Integrate ultrasonic/ToF obstacle detection, wheel odometry,
                  and multi-row headland turning.
                </p>
              </Card>
              <Card title="Phase D · Agronomic field trials">
                <p>
                  Partner with agronomy specialists to calibrate confidence
                  thresholds and validate spot-treatment efficacy.
                </p>
              </Card>
            </div>
          </>
        )}

        {slideIdx === 11 && (
          <>
            <h1>Team &amp; mentor details</h1>
            <p>
              BIRAC E-YUVA Fellowship evaluation · editable locally for your
              presentation session.
            </p>
            <div className="fields mt">
              <label className="field">
                Project team
                <input
                  placeholder="Enter team member names"
                  value={team}
                  onChange={(e) => {
                    setTeam(e.target.value);
                    localStorage.setItem("agrobot_team", e.target.value);
                  }}
                />
              </label>
              <label className="field">
                Mentor &amp; institution
                <input
                  placeholder="Enter mentor name and institution"
                  value={mentor}
                  onChange={(e) => {
                    setMentor(e.target.value);
                    localStorage.setItem("agrobot_mentor", e.target.value);
                  }}
                />
              </label>
            </div>
            <div className="inline-actions mt">
              <FlaskConical size={18} color="var(--accent)" />
              <Users size={18} color="var(--accent)" />
              <small>
                Saved automatically in browser localStorage for offline demos.
              </small>
            </div>
          </>
        )}
      </Card>

      <div className="list-row">
        <button
          className="button secondary"
          disabled={safePos === 0}
          onClick={() => setPos((p) => Math.max(0, p - 1))}
        >
          <ArrowLeft size={16} /> Previous
        </button>
        <div className="presentation-dots">
          {activeIndices.map((idx, i) => (
            <button
              key={ALL_SLIDES[idx].id}
              type="button"
              className={"presentation-dot " + (i === safePos ? "active" : "")}
              title={ALL_SLIDES[idx].title}
              onClick={() => setPos(i)}
            >
              {idx + 1}
            </button>
          ))}
        </div>
        <button
          className="button primary"
          disabled={safePos === activeIndices.length - 1}
          onClick={() =>
            setPos((p) => Math.min(activeIndices.length - 1, p + 1))
          }
        >
          Next <ArrowRight size={16} />
        </button>
      </div>
    </div>
  );
}
