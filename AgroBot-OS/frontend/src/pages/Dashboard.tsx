import { useEffect, useState } from "react";
import {
  Activity,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  BrainCircuit,
  Camera,
  CameraOff,
  Cpu,
  Droplets,
  Gamepad2,
  Leaf,
  Lightbulb,
  Route,
  ShieldAlert,
  Square,
  Wifi,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, assetUrl } from "../services/api";
import { TelemetryPoint } from "../hooks/useAgroBotSocket";
import {
  BotStateSnapshot,
  DualCameraChannelStatus,
  SideDetectionStatus,
} from "../types";
import {
  Action,
  Badge,
  Card,
  date,
  Empty,
  fmt,
  human,
  Metric,
  Notify,
  pct,
  SectionTitle,
  useData,
} from "../ui";
import { FieldSimulationView } from "../components/FieldSimulationView";
import { LeafOverlay, QualityBadge, v3BadgeInfo } from "../components/LeafOverlay";
import { chartTooltip } from "./Reports";

function sideLabel(det: SideDetectionStatus | undefined): {
  text: string;
  tone: "good" | "warn" | "danger" | "neutral";
} {
  return v3BadgeInfo(det?.v3_state, det?.camera_healthy ?? false, det?.raw_status);
}

export function DualCamCard({
  side,
  cam,
  det,
  simulation,
  onInspect,
  busy,
}: {
  side: "left" | "right";
  cam: DualCameraChannelStatus | undefined;
  det: SideDetectionStatus | undefined;
  simulation: boolean;
  onInspect: () => Promise<void>;
  busy: boolean;
}) {
  const [failed, setFailed] = useState(false);
  const [streamRev, setStreamRev] = useState(0);
  useEffect(() => {
    if (cam?.healthy) {
      setFailed(false);
      setStreamRev((r) => r + 1);
    }
  }, [cam?.healthy]);
  const healthy = Boolean(cam?.healthy) && !failed;
  const badge = sideLabel(det);
  const streamPath =
    (side === "left"
      ? "/api/cameras/left/stream"
      : "/api/cameras/right/stream") + (streamRev ? `?r=${streamRev}` : "");

  return (
    <div className="stack" style={{ gap: 8 }}>
      <div
        className="list-row"
        style={{ padding: 0, border: 0, justifyContent: "space-between" }}
      >
        <strong style={{ fontSize: 13 }}>
          {side === "left" ? "CAMERA 1 · LEFT" : "CAMERA 2 · RIGHT"}
        </strong>
        <div className="inline-actions">
          <Badge tone={healthy ? "good" : "danger"}>
            {healthy ? "Connected" : "Offline"}
          </Badge>
          <Badge tone={badge.tone}>{badge.text}</Badge>
        </div>
      </div>

      <div className="camera">
        {!healthy ? (
          <div className="camera-empty">
            <CameraOff />
            <span>{side.toUpperCase()} camera offline</span>
            <small>{cam?.last_error || "No video signal"}</small>
          </div>
        ) : (
          <>
            <img
              src={assetUrl(streamPath)}
              alt={`${side} maize inspection camera`}
              onError={() => setFailed(true)}
            />
            <LeafOverlay leaves={det?.leaves} />
          </>
        )}
        <div className="camera-label">
          <Badge tone={healthy ? "good" : "danger"}>
            {side.toUpperCase()} CAM
          </Badge>
          <span>
            {cam
              ? cam.simulation
                ? "SIMULATED STREAM"
                : "LIVE WEBCAM"
              : simulation
                ? "SIMULATED STREAM"
                : "LIVE WEBCAM"}
          </span>
        </div>
        {det && (
          <div
            style={{
              position: "absolute",
              left: 10,
              right: 10,
              bottom: 30,
              padding: "4px 8px",
              borderRadius: 6,
              background: "rgba(9, 17, 29, 0.84)",
              color: "#edf5fa",
              fontSize: 11,
              display: "flex",
              justifyContent: "space-between",
              gap: 8,
            }}
          >
            <span>
              AI: {det.condition ? human(det.condition) : badge.text}
              {det.category ? ` (${human(det.category)})` : ""} ·{" "}
              {det.leaf_count ?? 0} leaf ROI
            </span>
            <strong>{pct(det.confidence)}</strong>
          </div>
        )}
        <div className="camera-footer">
          <span>
            {cam?.resolution || "Unavailable"}
            {cam?.frozen ? " · FROZEN" : ""}
          </span>
          <span>{cam?.fps ?? 0} FPS</span>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 8,
          flexWrap: "wrap",
        }}
      >
        <div className="inline-actions">
          <small>
            {det?.timestamp
              ? `Last scan: ${new Date(det.timestamp).toLocaleTimeString()} · ${fmt(det.latency_ms, " ms")}`
              : "Awaiting inspection"}
          </small>
          <QualityBadge quality={det?.quality} />
        </div>
        <button
          type="button"
          className="button secondary"
          disabled={busy || !healthy}
          onClick={onInspect}
        >
          <Camera size={14} /> Inspect {side}
        </button>
      </div>
    </div>
  );
}

export function Dashboard({
  state,
  connected,
  ready,
  history,
  notify,
  onNavigate,
}: {
  state: BotStateSnapshot;
  connected: boolean;
  ready: boolean;
  history: TelemetryPoint[];
  notify: Notify;
  onNavigate: (p: string) => void;
}) {
  const { data: reports } = useData(api.getReportsSummary, 3000);
  const { data: analytics } = useData(() => api.getAnalytics(""), 4000);
  const { data: sprayHist } = useData(api.getSprayHistory, 3000);

  const [showSim3D, setShowSim3D] = useState(false);
  const [speed, setSpeed] = useState(30);
  const [sprayDur, setSprayDur] = useState(2.0);
  const [autoConfirm, setAutoConfirm] = useState(true);
  const [inspectBusy, setInspectBusy] = useState<"left" | "right" | null>(null);

  const arduino = state.arduino || state.esp32;
  const dualCam = state.cameras || state.camera;
  const dualDet = state.dual_detection;
  const dualSpray = state.dual_spray;

  const leftBadge = sideLabel(dualDet?.left);
  const rightBadge = sideLabel(dualDet?.right);

  const driveReady =
    ready &&
    !state.safety.estop_latched &&
    state.mode === "manual" &&
    (state.simulation_mode || arduino.connected) &&
    (!state.spray.active || Boolean(state.safety.allow_move_while_spraying));
  const sprayReady =
    ready &&
    !state.safety.estop_latched &&
    (state.simulation_mode || arduino.connected);
  const fullAutoActive = Boolean(dualSpray?.auto_mode_enabled) || state.vision_active;

  const rows = analytics?.inspections || [];
  const diseaseDist = (reports?.disease_stats || []).slice(0, 6).map((d) => ({
    name: human(d.label),
    count: d.count,
  }));
  const confidenceBuckets = [
    { label: "0-49%", count: 0 },
    { label: "50-64%", count: 0 },
    { label: "65-84%", count: 0 },
    { label: "85-100%", count: 0 },
  ];
  rows
    .filter((r) => r.confidence != null)
    .forEach((r) => {
      const c = r.confidence || 0;
      confidenceBuckets[
        c < 0.5 ? 0 : c < 0.65 ? 1 : c < 0.85 ? 2 : 3
      ].count++;
    });

  const runMove = async (dir: string) => {
    if (!driveReady) return;
    try {
      await api.moveDirection(dir, speed);
    } catch (e) {
      notify(e instanceof Error ? e.message : "Move failed", "error");
    }
  };

  const runStop = () => {
    void api.stopMotor().catch(() => {});
  };

  const applyScenario = async (left: string, right: string) => {
    try {
      await api.setCameraSimScenario({ left, right });
      notify(`Scenario: Left=${left}, Right=${right}`);
    } catch (e) {
      notify(e instanceof Error ? e.message : "Scenario failed", "error");
    }
  };

  return (
    <>
      <SectionTitle
        title="Farm Operations Overview"
        description="Dual-Camera AI Precision Spraying Mission Control · Arduino Uno + Raspberry Pi 5"
        actions={
          <>
            <Badge tone={state.simulation_mode ? "warn" : "good"}>
              {state.simulation_mode
                ? "SIMULATION ENVIRONMENT"
                : "HARDWARE CONNECTED"}
            </Badge>
            {!fullAutoActive ? (
              <Action
                variant="primary"
                disabled={!sprayReady}
                notify={notify}
                onClick={async () => {
                  await api.setSprayAutoMode({
                    enabled: true,
                    confirmed: true,
                    pulse_duration_sec: sprayDur,
                  });
                  await api.startVision();
                }}
                success="Full Automatic Mode started (AI scan + steering + spray)"
              >
                <Route size={15} /> Start Automatic Mode
              </Action>
            ) : (
              <Action
                variant="danger"
                notify={notify}
                onClick={async () => {
                  if (state.vision_active) {
                    await api.stopVision();
                  }
                  if (dualSpray?.auto_mode_enabled) {
                    await api.setSprayAutoMode({
                      enabled: false,
                      confirmed: true,
                    });
                  }
                }}
                success="Automatic Mode stopped"
              >
                <Square size={14} /> Stop Automatic Mode
              </Action>
            )}
            <button
              type="button"
              className="button secondary"
              onClick={() => onNavigate("scanner")}
            >
              <Camera size={15} /> Crop Scanner <ArrowRight size={14} />
            </button>
          </>
        }
      />

      {/* Top KPI Row */}
      <div className="grid four">
        <Metric
          label="Arduino & Rover Link"
          icon={<Wifi size={18} />}
          value={connected && arduino.connected ? "Online" : "Offline"}
          detail={
            state.simulation_mode
              ? "Simulation · 115200 protocol"
              : `${arduino.port} · ${fmt(arduino.ack_latency_ms, " ms")}`
          }
        />
        <Metric
          label="Spray Decision"
          icon={<Droplets size={18} />}
          value={dualSpray?.decision || "NONE"}
          detail={dualSpray?.decision_reason || "Waiting for detection"}
        />
        <Metric
          label="AI Engine"
          icon={<BrainCircuit size={18} />}
          value={state.ai.model_loaded ? "Ready" : "Unavailable"}
          detail="Dual-camera MobileNetV2 INT8"
        />
        <Metric
          label="Total Inspections"
          icon={<Leaf size={18} />}
          value={reports?.total_inspections ?? 0}
          detail={`L: ${reports?.left_diseased_count ?? 0} · R: ${reports?.right_diseased_count ?? 0} diseased`}
        />
      </div>

      {/* A. LIVE CAMERA MONITORING */}
      <Card
        title="A. Live Camera Monitoring"
        subtitle="Simultaneous independent Left & Right USB camera pipelines with ONNX detection overlay"
        className="mt"
        action={
          <div className="inline-actions">
            {state.simulation_mode && (
              <button
                type="button"
                className="button ghost"
                onClick={() => setShowSim3D((v) => !v)}
              >
                {showSim3D ? "Dual Camera Streams" : "3D Field Sim"}
              </button>
            )}
            <Badge tone={dualCam.all_healthy ? "good" : "warn"}>
              {dualCam.all_healthy
                ? "2 / 2 Cameras Online"
                : dualCam.healthy
                  ? "1 / 2 Cameras Online"
                  : "Cameras Offline"}
            </Badge>
          </div>
        }
      >
        {showSim3D && state.simulation_mode ? (
          <FieldSimulationView state={state} overlay allowFullscreen />
        ) : (
          <div className="grid two">
            <DualCamCard
              side="left"
              cam={dualCam.left}
              det={dualDet?.left}
              simulation={state.simulation_mode}
              busy={inspectBusy !== null}
              onInspect={async () => {
                setInspectBusy("left");
                try {
                  await api.inspectLeftCamera();
                  notify("Left camera inspection completed");
                } catch (e) {
                  notify(
                    e instanceof Error ? e.message : "Left inspect failed",
                    "error",
                  );
                } finally {
                  setInspectBusy(null);
                }
              }}
            />
            <DualCamCard
              side="right"
              cam={dualCam.right}
              det={dualDet?.right}
              simulation={state.simulation_mode}
              busy={inspectBusy !== null}
              onInspect={async () => {
                setInspectBusy("right");
                try {
                  await api.inspectRightCamera();
                  notify("Right camera inspection completed");
                } catch (e) {
                  notify(
                    e instanceof Error ? e.message : "Right inspect failed",
                    "error",
                  );
                } finally {
                  setInspectBusy(null);
                }
              }}
            />
          </div>
        )}

        {state.simulation_mode && (
          <div className="sim-toolbar" style={{ marginTop: 12 }}>
            <small>Evaluator simulation presets:</small>
            <div className="inline-actions">
              <button
                type="button"
                className="button ghost"
                onClick={() => applyScenario("diseased", "healthy")}
              >
                L: Disease / R: Healthy
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={() => applyScenario("healthy", "diseased")}
              >
                L: Healthy / R: Disease
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={() => applyScenario("diseased", "diseased")}
              >
                Both Diseased
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={() => applyScenario("healthy", "healthy")}
              >
                Both Healthy
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={() => applyScenario("offline", "healthy")}
              >
                L: Offline
              </button>
              <button
                type="button"
                className="button ghost"
                onClick={() => applyScenario("uncertain", "uncertain")}
              >
                Uncertain
              </button>
            </div>
          </div>
        )}
      </Card>

      {/* B. SIDE-SPECIFIC DETECTION */}
      <div className="grid two mt">
        {(
          [
            { title: "LEFT SIDE DETECTION", st: dualDet?.left, b: leftBadge },
            { title: "RIGHT SIDE DETECTION", st: dualDet?.right, b: rightBadge },
          ] as const
        ).map((item) => (
          <Card
            key={item.title}
            title={item.title}
            action={<Badge tone={item.b.tone}>{item.b.text}</Badge>}
          >
            <div className="label-value">
              Condition
              <strong>
                {item.st?.condition
                  ? `${human(item.st.condition)}${item.st.category ? ` (${human(item.st.category)})` : ""}`
                  : item.b.text}
              </strong>
            </div>
            <div className="label-value">
              Localized Leaves / Latency
              <strong>
                {item.st?.leaf_count ?? 0} ROI(s) · {fmt(item.st?.latency_ms, " ms")}
              </strong>
            </div>
            <div className="label-value">
              Confidence<strong>{pct(item.st?.confidence)}</strong>
            </div>
            <div className="label-value">
              Stability frames
              <strong>
                {item.st?.consecutive_disease_frames ?? 0} /{" "}
                {dualDet?.stability_frames_required ?? 2}
              </strong>
            </div>
            <div className="label-value">
              Confirmed disease
              <strong>
                {item.st?.stable_disease_confirmed ? "YES" : "NO"}
              </strong>
            </div>
            {item.st?.leaves && item.st.leaves.length > 0 && (
              <div style={{ marginTop: 6, paddingTop: 6, borderTop: "1px solid var(--border)" }}>
                <small style={{ display: "block", marginBottom: 4 }}>
                  Per-leaf tracked ROIs:
                </small>
                {item.st.leaves.map((l) => (
                  <div
                    key={`${l.leaf_index}-${l.track_id || ""}`}
                    className="label-value"
                    style={{ fontSize: 12 }}
                  >
                    <span>
                      Leaf {l.track_id || l.leaf_index} [{l.bbox.join(", ")}]
                    </span>
                    <strong>
                      {l.condition ? human(l.condition) : l.v3_state} ({pct(l.confidence)})
                    </strong>
                  </div>
                ))}
              </div>
            )}
          </Card>
        ))}
      </div>

      {/* C. SPRAY CONTROL PANEL & D. ROVER CONTROL */}
      <div className="grid two mt">
        <Card
          title="C. Spray Control Panel"
          subtitle="Independent Left & Right L298N pump & LED actuators"
          action={
            <Badge tone={dualSpray?.any_active ? "warn" : "neutral"}>
              {dualSpray?.auto_mode_enabled
                ? "AUTO SPRAY ON"
                : dualSpray?.any_active
                  ? "SPRAYING"
                  : "MANUAL / IDLE"}
            </Badge>
          }
        >
          <div className="grid two" style={{ gap: 10 }}>
            <div className="label-value">
              Left Pump ({state.simulation_mode ? "Sim" : "Arduino ACK"})
              <Badge tone={arduino.left_pump_on ? "warn" : "neutral"}>
                {arduino.left_pump_on
                  ? `ON (${dualSpray?.left.remaining_sec ?? 0}s)`
                  : dualSpray?.left.cooldown_remaining_sec
                    ? `Cooldown ${dualSpray.left.cooldown_remaining_sec}s`
                    : "OFF"}
              </Badge>
            </div>
            <div className="label-value">
              Right Pump ({state.simulation_mode ? "Sim" : "Arduino ACK"})
              <Badge tone={arduino.right_pump_on ? "warn" : "neutral"}>
                {arduino.right_pump_on
                  ? `ON (${dualSpray?.right.remaining_sec ?? 0}s)`
                  : dualSpray?.right.cooldown_remaining_sec
                    ? `Cooldown ${dualSpray.right.cooldown_remaining_sec}s`
                    : "OFF"}
              </Badge>
            </div>
          </div>

          <label className="field mt">
            Spray pulse duration: {sprayDur.toFixed(1)}s (max{" "}
            {state.safety.pump_max_duration_sec}s)
            <input
              type="range"
              min={0.5}
              max={state.safety.pump_max_duration_sec}
              step={0.5}
              value={sprayDur}
              onChange={(e) => setSprayDur(+e.target.value)}
            />
          </label>

          <div className="inline-actions mt">
            <Action
              disabled={
                !sprayReady ||
                Boolean(dualSpray?.auto_mode_enabled) ||
                Boolean(dualSpray?.left.active)
              }
              notify={notify}
              onClick={() => api.sprayLeft(sprayDur)}
              success="Left pump command acknowledged"
            >
              <Droplets size={14} /> Left Pump ON
            </Action>
            <Action
              disabled={
                !sprayReady ||
                Boolean(dualSpray?.auto_mode_enabled) ||
                Boolean(dualSpray?.right.active)
              }
              notify={notify}
              onClick={() => api.sprayRight(sprayDur)}
              success="Right pump command acknowledged"
            >
              <Droplets size={14} /> Right Pump ON
            </Action>
            <Action
              disabled={
                !sprayReady ||
                Boolean(dualSpray?.auto_mode_enabled) ||
                Boolean(dualSpray?.any_active)
              }
              notify={notify}
              onClick={() => api.sprayBoth(sprayDur)}
              success="Both pumps command acknowledged"
            >
              <Droplets size={14} /> Both Pumps ON
            </Action>
            <Action
              variant="danger"
              notify={notify}
              onClick={api.sprayStop}
              success="All pumps stopped"
            >
              <Square size={14} /> Stop Pumps
            </Action>
          </div>

          <div
            style={{
              marginTop: 12,
              paddingTop: 10,
              borderTop: "1px solid var(--border)",
            }}
          >
            {!dualSpray?.auto_mode_enabled ? (
              <>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={autoConfirm}
                    onChange={(e) => setAutoConfirm(e.target.checked)}
                  />{" "}
                  Confirm automatic dual-camera precision spraying
                </label>
                <div className="inline-actions mt">
                  <Action
                    disabled={!sprayReady || !autoConfirm}
                    notify={notify}
                    onClick={() =>
                      api.setSprayAutoMode({
                        enabled: true,
                        confirmed: autoConfirm,
                        pulse_duration_sec: sprayDur,
                      })
                    }
                    success="Automatic spraying activated"
                  >
                    Enable Automatic Spraying
                  </Action>
                </div>
              </>
            ) : (
              <Action
                variant="danger"
                notify={notify}
                onClick={() =>
                  api.setSprayAutoMode({ enabled: false, confirmed: true })
                }
                success="Automatic spraying disabled"
              >
                Disable Automatic Spraying
              </Action>
            )}
            <small style={{ display: "block", marginTop: 8 }}>
              Last spray event: {dualSpray?.last_event_summary || "None yet"} ·
              Arduino ACK: {arduino.last_command_ack || "Waiting"}
            </small>
          </div>
        </Card>

        <Card
          title="D. Rover Control"
          subtitle="Independent 4-motor differential drive · supports moving while spraying"
          action={
            <Badge tone={driveReady ? "good" : "warn"}>
              {driveReady ? "Drive Ready" : human(state.mode)}
            </Badge>
          }
        >
          <div className="inline-actions">
            <Action
              variant={state.mode === "manual" ? "primary" : "secondary"}
              disabled={!ready}
              notify={notify}
              onClick={async () => {
                if (state.vision_active) await api.stopVision();
                await api.setMode("manual");
              }}
              success="Manual mode active"
            >
              <Gamepad2 size={14} /> Manual Mode
            </Action>
            <Action
              variant={
                state.mode === "vision" && state.vision_active
                  ? "primary"
                  : "secondary"
              }
              disabled={!sprayReady}
              notify={notify}
              onClick={api.startVision}
              success="Autonomous Vision navigation active"
            >
              <Route size={14} /> Auto / Vision Mode
            </Action>
            <Action
              variant="danger"
              notify={notify}
              onClick={api.triggerEstop}
              success="Emergency stop latched"
            >
              <ShieldAlert size={14} /> E-STOP
            </Action>
          </div>

          <label className="field mt">
            Drive Speed: {speed}% (max {state.safety.max_motor_speed}%)
            <input
              type="range"
              min={10}
              max={state.safety.max_motor_speed}
              value={speed}
              onChange={(e) => setSpeed(+e.target.value)}
            />
          </label>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(3, 68px)",
              gap: 8,
              justifyContent: "center",
              marginTop: 12,
            }}
          >
            <span />
            <button
              type="button"
              className="button secondary"
              aria-label="Forward"
              disabled={!driveReady}
              onPointerDown={() => void runMove("forward")}
              onPointerUp={runStop}
              onPointerLeave={runStop}
            >
              <ArrowUp size={18} />
            </button>
            <span />
            <button
              type="button"
              className="button secondary"
              aria-label="Left"
              disabled={!driveReady}
              onPointerDown={() => void runMove("rotate_left")}
              onPointerUp={runStop}
              onPointerLeave={runStop}
            >
              <ArrowLeft size={18} />
            </button>
            <button
              type="button"
              className="button danger"
              aria-label="Stop"
              onClick={runStop}
            >
              <Square size={16} />
            </button>
            <button
              type="button"
              className="button secondary"
              aria-label="Right"
              disabled={!driveReady}
              onPointerDown={() => void runMove("rotate_right")}
              onPointerUp={runStop}
              onPointerLeave={runStop}
            >
              <ArrowRight size={18} />
            </button>
            <span />
            <button
              type="button"
              className="button secondary"
              aria-label="Backward"
              disabled={!driveReady}
              onPointerDown={() => void runMove("backward")}
              onPointerUp={runStop}
              onPointerLeave={runStop}
            >
              <ArrowDown size={18} />
            </button>
            <span />
          </div>

          <div className="grid two mt">
            <div className="label-value">
              Left Motors PWM<strong>{arduino.left_speed}%</strong>
            </div>
            <div className="label-value">
              Right Motors PWM<strong>{arduino.right_speed}%</strong>
            </div>
          </div>
        </Card>
      </div>

      {/* E. HARDWARE MONITORING */}
      <Card
        title="E. Hardware Monitoring"
        subtitle="Raspberry Pi 5, Arduino Uno serial link, cameras, pumps, LEDs and safety state"
        className="mt"
        action={
          <button
            className="button ghost"
            onClick={() => onNavigate("hardware")}
          >
            Full diagnostics <ArrowRight size={14} />
          </button>
        }
      >
        <div className="grid four" style={{ gap: 10 }}>
          <div className="label-value">
            Arduino Uno
            <Badge tone={arduino.connected ? "good" : "danger"}>
              {arduino.connected ? "Connected" : "Offline"}
            </Badge>
          </div>
          <div className="label-value">
            Raspberry Pi Host
            <Badge tone={connected ? "good" : "danger"}>
              {connected ? `${state.telemetry.cpu_percent}% CPU` : "Offline"}
            </Badge>
          </div>
          <div className="label-value">
            Left Camera
            <Badge tone={dualCam.left?.healthy ? "good" : "danger"}>
              {dualCam.left?.healthy ? "Online" : "Offline"}
            </Badge>
          </div>
          <div className="label-value">
            Right Camera
            <Badge tone={dualCam.right?.healthy ? "good" : "danger"}>
              {dualCam.right?.healthy ? "Online" : "Offline"}
            </Badge>
          </div>
          <div className="label-value">
            Left Pump (A0/A1/A4)
            <Badge
              tone={
                !arduino.connected
                  ? "danger"
                  : arduino.left_pump_on
                    ? "warn"
                    : "neutral"
              }
            >
              {!arduino.connected
                ? "Unknown"
                : arduino.left_pump_on
                  ? "ON"
                  : "OFF"}
            </Badge>
          </div>
          <div className="label-value">
            Right Pump (A2/A3/A5)
            <Badge
              tone={
                !arduino.connected
                  ? "danger"
                  : arduino.right_pump_on
                    ? "warn"
                    : "neutral"
              }
            >
              {!arduino.connected
                ? "Unknown"
                : arduino.right_pump_on
                  ? "ON"
                  : "OFF"}
            </Badge>
          </div>
          <div className="label-value">
            <Lightbulb size={13} /> Left LED (D11)
            <Badge tone={arduino.left_light_on ? "good" : "neutral"}>
              {arduino.left_light_on ? "ON" : "OFF"}
            </Badge>
          </div>
          <div className="label-value">
            <Lightbulb size={13} /> Right LED (D12)
            <Badge tone={arduino.right_light_on ? "good" : "neutral"}>
              {arduino.right_light_on ? "ON" : "OFF"}
            </Badge>
          </div>
        </div>

        <div className="grid three mt" style={{ gap: 10 }}>
          <div className="label-value">
            Serial ACK Status
            <strong>
              {arduino.comm_timed_out
                ? "Watchdog Timeout"
                : arduino.last_command_ack || arduino.last_ack || "Ready"}
            </strong>
          </div>
          <div className="label-value">
            Last Heartbeat
            <strong>
              #{arduino.heartbeat_count} (
              {arduino.last_heartbeat_iso
                ? new Date(arduino.last_heartbeat_iso).toLocaleTimeString()
                : "Active"}
              )
            </strong>
          </div>
          <div className="label-value">
            Emergency Stop
            <Badge tone={state.safety.estop_latched ? "danger" : "good"}>
              {state.safety.estop_latched ? "LATCHED" : "CLEAR"}
            </Badge>
          </div>
        </div>

        <div style={{ height: 140, marginTop: 12 }}>
          <ResponsiveContainer>
            <LineChart data={history.slice(-30)}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
              <XAxis dataKey="time" hide />
              <YAxis domain={[0, 100]} width={30} />
              <Tooltip contentStyle={chartTooltip} />
              <Line
                type="monotone"
                dataKey="cpu"
                name="CPU %"
                stroke="#34d399"
                dot={false}
                strokeWidth={2}
              />
              <Line
                type="monotone"
                dataKey="ram"
                name="RAM %"
                stroke="#38bdf8"
                dot={false}
                strokeWidth={2}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* F. AI ANALYTICS */}
      <Card
        title="F. AI Analytics"
        subtitle="Side-specific detections, disease distribution, confidence histogram and spray log"
        className="mt"
        action={
          <button
            className="button ghost"
            onClick={() => onNavigate("analytics")}
          >
            Full analytics <ArrowRight size={14} />
          </button>
        }
      >
        <div className="grid four">
          <Metric
            label="Total Inspections"
            value={reports?.total_inspections ?? 0}
            icon={<Leaf size={17} />}
          />
          <Metric
            label="Left-Side Diseased"
            value={reports?.left_diseased_count ?? 0}
            icon={<Activity size={17} />}
          />
          <Metric
            label="Right-Side Diseased"
            value={reports?.right_diseased_count ?? 0}
            icon={<Activity size={17} />}
          />
          <Metric
            label="Both-Side Sprays"
            value={reports?.both_side_detections ?? 0}
            icon={<Cpu size={17} />}
          />
        </div>

        <div className="grid two mt">
          <div>
            <strong style={{ fontSize: 13 }}>Disease distribution</strong>
            {diseaseDist.length ? (
              <div style={{ height: 180, marginTop: 8 }}>
                <ResponsiveContainer>
                  <BarChart data={diseaseDist}>
                    <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                    <XAxis dataKey="name" />
                    <YAxis allowDecimals={false} width={28} />
                    <Tooltip contentStyle={chartTooltip} />
                    <Bar dataKey="count" fill="#34d399" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <Empty text="No inspections yet" />
            )}
          </div>
          <div>
            <strong style={{ fontSize: 13 }}>Detection confidence chart</strong>
            {rows.length ? (
              <div style={{ height: 180, marginTop: 8 }}>
                <ResponsiveContainer>
                  <BarChart data={confidenceBuckets}>
                    <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
                    <XAxis dataKey="label" />
                    <YAxis allowDecimals={false} width={28} />
                    <Tooltip contentStyle={chartTooltip} />
                    <Bar dataKey="count" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <Empty text="No confidence data yet" />
            )}
          </div>
        </div>

        <div className="mt">
          <strong style={{ fontSize: 13 }}>Recent spray history</strong>
          {sprayHist?.events.length ? (
            <div className="table-wrap mt">
              <table>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Side</th>
                    <th>Action</th>
                    <th>Duration</th>
                    <th>Environment</th>
                  </tr>
                </thead>
                <tbody>
                  {sprayHist.events.slice(0, 6).map((e) => (
                    <tr key={e.id}>
                      <td>{date(e.timestamp)}</td>
                      <td>{human(e.side || "both")}</td>
                      <td>{human(e.action)}</td>
                      <td>{e.duration_sec == null ? "—" : e.duration_sec + "s"}</td>
                      <td>{e.simulation ? "Simulation" : "Hardware"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty text="No spray events recorded" />
          )}
        </div>
      </Card>
    </>
  );
}
