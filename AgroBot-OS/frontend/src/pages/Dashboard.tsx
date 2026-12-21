import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Camera,
  Cpu,
  Droplets,
  Gamepad2,
  Leaf,
  Maximize2,
  Route,
  Thermometer,
  Wifi,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../services/api";
import { TelemetryPoint } from "../hooks/useAgroBotSocket";
import { BotStateSnapshot } from "../types";
import {
  Badge,
  Camera as CameraPanel,
  Card,
  Empty,
  fmt,
  human,
  Loading,
  Metric,
  pct,
  ResultStatus,
  SectionTitle,
  useData,
} from "../ui";
import { chartTooltip } from "./Reports";

export function Dashboard({
  state,
  connected,
  history,
  onNavigate,
}: {
  state: BotStateSnapshot;
  connected: boolean;
  history: TelemetryPoint[];
  onNavigate: (p: string) => void;
}) {
  const { data: reports, error: reportsError } = useData(
    api.getReportsSummary,
    3000,
  );
  const { data: inspections } = useData(api.getDiseaseHistory, 4000);
  const { data: missions } = useData(api.getMissions, 4000);
  const { data: logs } = useData(api.getLogs, 3000);

  const routePct =
    state.route.running && state.route.total_steps > 0
      ? Math.round(
          ((state.route.current_step_index + 1) / state.route.total_steps) *
            100,
        )
      : 0;

  return (
    <>
      <SectionTitle
        title="Farm Operations Overview"
        description="Agricultural robotics command centre · monitor rover telemetry, field simulation and crop AI."
        actions={
          <>
            <Badge tone={state.simulation_mode ? "warn" : "good"}>
              {state.simulation_mode
                ? "SIMULATION ENVIRONMENT"
                : "HARDWARE CONNECTED"}
            </Badge>
            <button
              className="button primary"
              onClick={() => onNavigate("scanner")}
            >
              <Camera size={15} /> Start crop inspection <ArrowRight size={14} />
            </button>
          </>
        }
      />

      <div className="grid four">
        <Metric
          label="Rover connection"
          icon={<Wifi size={18} />}
          value={
            connected
              ? state.esp32.connected
                ? "Online"
                : "Link offline"
              : "Disconnected"
          }
          detail={
            state.simulation_mode
              ? "Laptop simulation · no actuators"
              : `ESP32 (${state.esp32.port})`
          }
        />
        <Metric
          label="Operational status"
          icon={<Gamepad2 size={18} />}
          value={human(state.mode)}
          detail={
            state.safety.estop_latched
              ? "E-STOP LATCHED"
              : state.spray.active
                ? "Simulated spray active"
                : "Operator supervised"
          }
        />
        <Metric
          label="AI engine"
          icon={<BrainCircuit size={18} />}
          value={state.ai.model_loaded ? "Ready" : "Unavailable"}
          detail="MobileNetV2 · INT8 ONNX"
        />
        <Metric
          label="Crop inspections"
          icon={<Leaf size={18} />}
          value={reports?.total_inspections ?? "—"}
          detail={reportsError || "Stored inspection records"}
        />
      </div>

      <div className="grid main-grid mt">
        <Card
          title="Live camera & field simulation"
          subtitle={
            state.simulation_mode
              ? "Deterministic generated scene · retains backend stream fallback"
              : "Live USB camera feed"
          }
          action={
            <Badge tone={state.camera.healthy ? "good" : "danger"}>
              {state.camera.healthy ? "Available" : "Offline"}
            </Badge>
          }
        >
          <CameraPanel state={state} allowFullscreen />
          <div className="quick-grid mt">
            <button className="quick" onClick={() => onNavigate("rover")}>
              <Gamepad2 size={20} /> Rover control
            </button>
            <button className="quick" onClick={() => onNavigate("missions")}>
              <Route size={20} /> Missions
            </button>
            <button className="quick" onClick={() => onNavigate("spray")}>
              <Droplets size={20} /> Smart spray
            </button>
          </div>
        </Card>

        <div className="stack">
          <Card
            title="System resource telemetry"
            subtitle={`Host ${state.telemetry.platform} · ${state.telemetry.arch}`}
            action={
              <button
                className="button ghost"
                onClick={() => onNavigate("hardware")}
              >
                Details <ArrowRight size={14} />
              </button>
            }
          >
            <div className="grid three" style={{ gap: 8, marginBottom: 10 }}>
              <div className="label-value">
                CPU <strong>{state.telemetry.cpu_percent}%</strong>
              </div>
              <div className="label-value">
                RAM <strong>{state.telemetry.ram_percent}%</strong>
              </div>
              <div className="label-value">
                <Thermometer size={13} /> Temp{" "}
                <strong>{fmt(state.telemetry.temperature_c, "°C")}</strong>
              </div>
            </div>
            <div style={{ height: 145 }}>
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

          <Card
            title="Mission progress"
            action={
              <button
                className="button ghost"
                onClick={() => onNavigate("presentation")}
              >
                <Maximize2 size={14} /> Demo
              </button>
            }
          >
            {state.route.running ? (
              <div className="stack">
                <div className="label-value">
                  {state.route.route_name || "Active route"}
                  <strong>
                    Step {state.route.current_step_index + 1} /{" "}
                    {state.route.total_steps}
                  </strong>
                </div>
                <div className="progress">
                  <i style={{ width: routePct + "%" }} />
                </div>
                <small>
                  {state.route.paused
                    ? "Paused by operator"
                    : `${state.route.step_remaining_sec.toFixed(1)}s remaining in step`}
                </small>
              </div>
            ) : state.ai_patrol.running ? (
              <div className="label-value">
                AI crop patrol
                <strong>{human(state.ai_patrol.phase)}</strong>
              </div>
            ) : missions?.missions.length ? (
              missions.missions.slice(0, 2).map((m) => (
                <div key={m.id} className="list-row">
                  <div>
                    <strong>{m.name}</strong>
                    <small>
                      {human(m.mode)} · {m.duration_sec.toFixed(1)}s
                    </small>
                  </div>
                  <ResultStatus status={m.status} />
                </div>
              ))
            ) : (
              <Empty
                text="No active mission"
                detail="Start a timed route or AI patrol from Missions."
              />
            )}
          </Card>
        </div>
      </div>

      <div className="grid two mt">
        <Card
          title="Recent crop inspections"
          action={
            <button
              className="button ghost"
              onClick={() => onNavigate("analytics")}
            >
              All records <ArrowRight size={14} />
            </button>
          }
        >
          {!inspections ? (
            <Loading />
          ) : inspections.inspections.length ? (
            inspections.inspections.slice(0, 4).map((r) => (
              <div key={r.id} className="list-row">
                <div>
                  <strong>
                    {r.condition ? human(r.condition) : human(r.status)}
                  </strong>
                  <small>
                    {pct(r.confidence)} ·{" "}
                    {r.latency_ms == null ? "—" : r.latency_ms + " ms"} ·{" "}
                    {human(r.source)}
                  </small>
                </div>
                <ResultStatus status={r.status} />
              </div>
            ))
          ) : (
            <Empty
              text="No inspections yet"
              detail="Scan a maize leaf in AI Crop Scanner."
            />
          )}
        </Card>

        <Card
          title="Recent alerts and events"
          action={<Activity size={17} color="var(--accent)" />}
        >
          {!logs ? (
            <Loading />
          ) : logs.logs.length ? (
            logs.logs.slice(0, 4).map((l) => (
              <div key={l.id} className="list-row">
                <div>
                  <strong>{l.message}</strong>
                  <small>
                    {l.source} · {new Date(l.timestamp).toLocaleTimeString()} ·{" "}
                    {l.simulation == null
                      ? "Legacy"
                      : l.simulation
                        ? "Simulation"
                        : "Hardware"}
                  </small>
                </div>
                <Badge
                  tone={
                    ["CRITICAL", "ERROR"].includes(l.level)
                      ? "danger"
                      : l.level === "WARNING"
                        ? "warn"
                        : "neutral"
                  }
                >
                  {l.level}
                </Badge>
              </div>
            ))
          ) : (
            <Empty text="No system events" />
          )}
        </Card>
      </div>
    </>
  );
}
