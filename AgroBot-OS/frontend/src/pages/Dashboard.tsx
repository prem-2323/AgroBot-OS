import {
  Activity,
  ArrowRight,
  Camera,
  Cpu,
  Droplets,
  Gamepad2,
  Leaf,
  Route,
  Signal,
  Thermometer,
  Wifi,
} from "lucide-react";
import { api } from "../services/api";
import { BotStateSnapshot } from "../types";
import {
  Badge,
  Camera as CameraPanel,
  Card,
  Empty,
  human,
  Loading,
  Metric,
  ResultStatus,
  SectionTitle,
  useData,
} from "../ui";

export function Dashboard({
  state,
  connected,
  onNavigate,
}: {
  state: BotStateSnapshot;
  connected: boolean;
  onNavigate: (p: string) => void;
}) {
  const { data: reports, error: reportsError } = useData(
    api.getReportsSummary,
    3000,
  );
  const { data: missions } = useData(api.getMissions, 4000);
  const { data: logs } = useData(api.getLogs, 3000);
  const latest = state.ai.last_result;
  return (
    <>
      <SectionTitle
        title="Farm Operations Overview"
        description="Monitor your rover, inspect maize crops and supervise field missions."
        actions={
          <button
            className="button primary"
            onClick={() => onNavigate("scanner")}
          >
            <Camera size={15} /> Start crop inspection <ArrowRight size={14} />
          </button>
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
            state.simulation_mode ? "Laptop simulation" : "ESP32 actuator link"
          }
        />
        <Metric
          label="Operating mode"
          icon={<Gamepad2 size={18} />}
          value={human(state.mode)}
          detail={
            state.safety.estop_latched
              ? "Emergency stop latched"
              : "Operator supervised"
          }
        />
        <Metric
          label="Crop inspections"
          icon={<Leaf size={18} />}
          value={reports?.total_inspections ?? "—"}
          detail={reportsError || "Stored inspection records"}
        />
        <Metric
          label="AI engine"
          icon={<Cpu size={18} />}
          value={state.ai.model_loaded ? "Ready" : "Unavailable"}
          detail="MobileNetV2 • INT8 ONNX"
        />
      </div>
      <div className="grid main-grid mt">
        <Card
          title="Rover camera"
          subtitle="Live camera view"
          action={
            <Badge tone={state.camera.healthy ? "good" : "danger"}>
              {state.camera.healthy ? "Available" : "Offline"}
            </Badge>
          }
        >
          <CameraPanel state={state} />
          <div className="list-row">
            <div>
              <strong>Camera stream</strong>
              <small>
                {state.simulation_mode
                  ? "Generated scene for evaluator demonstration"
                  : "USB camera on rover"}
              </small>
            </div>
            <button
              className="button secondary"
              onClick={() => onNavigate("rover")}
            >
              Rover control <ArrowRight size={14} />
            </button>
          </div>
        </Card>
        <div className="stack">
          <Card
            title="System health"
            subtitle="Live connectivity and resource usage"
          >
            <div className="list">
              <div className="list-row">
                <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                  <Cpu size={17} />
                  <div>
                    <strong>Host CPU</strong>
                    <small>
                      {state.telemetry.platform} · {state.telemetry.arch}
                    </small>
                  </div>
                </div>
                <strong>{state.telemetry.cpu_percent}%</strong>
              </div>
              <div className="list-row">
                <div>
                  <strong>Memory</strong>
                  <small>
                    {state.telemetry.ram_used_gb} /{" "}
                    {state.telemetry.ram_total_gb} GB
                  </small>
                </div>
                <strong>{state.telemetry.ram_percent}%</strong>
              </div>
              <div className="list-row">
                <div>
                  <strong>
                    <Thermometer size={14} /> CPU temperature
                  </strong>
                  <small>Physical sensor</small>
                </div>
                <strong>
                  {state.telemetry.temperature_c === null
                    ? "Unavailable"
                    : state.telemetry.temperature_c + "°C"}
                </strong>
              </div>
              <div className="list-row">
                <div>
                  <strong>
                    <Signal size={14} /> ESP32 link
                  </strong>
                  <small>{state.esp32.port}</small>
                </div>
                <Badge tone={state.esp32.connected ? "good" : "danger"}>
                  {state.esp32.connected ? "Connected" : "Offline"}
                </Badge>
              </div>
            </div>
            <button
              className="button ghost full mt"
              onClick={() => onNavigate("hardware")}
            >
              Hardware diagnostics <ArrowRight size={14} />
            </button>
          </Card>
          <Card
            title="Last AI inspection"
            action={<Leaf size={19} color="var(--accent)" />}
          >
            {latest ? (
              <>
                <div className="list-row">
                  <div>
                    <strong>
                      {latest.condition
                        ? human(latest.condition)
                        : human(latest.status)}
                    </strong>
                    <small>
                      {latest.source === "upload"
                        ? "Image upload"
                        : "Camera capture"}
                    </small>
                  </div>
                  <ResultStatus status={latest.status} />
                </div>
                <div className="label-value">
                  Confidence
                  <strong>
                    {latest.confidence == null
                      ? "—"
                      : Math.round(latest.confidence * 100) + "%"}
                  </strong>
                </div>
              </>
            ) : (
              <Empty
                text="Awaiting a scan"
                detail="Capture or upload a maize leaf to begin."
              />
            )}
          </Card>
        </div>
      </div>
      <div className="grid two mt">
        <Card title="Quick actions">
          <div className="quick-grid">
            <button className="quick" onClick={() => onNavigate("rover")}>
              <Gamepad2 size={23} /> Manual control
            </button>
            <button className="quick" onClick={() => onNavigate("missions")}>
              <Route size={23} /> Plan a mission
            </button>
            <button className="quick" onClick={() => onNavigate("spray")}>
              <Droplets size={23} /> Smart spraying
            </button>
          </div>
        </Card>
        <Card
          title="Recent missions"
          action={
            <button
              className="button ghost"
              onClick={() => onNavigate("analytics")}
            >
              View history
            </button>
          }
        >
          {!missions ? (
            <Loading />
          ) : missions.missions.length ? (
            missions.missions.slice(0, 3).map((m) => (
              <div key={m.id} className="list-row">
                <div>
                  <strong>{m.name}</strong>
                  <small>
                    {human(m.mode)} · {m.duration_sec.toFixed(1)}s ·{" "}
                    {m.simulation == null
                      ? "Legacy"
                      : m.simulation
                        ? "Simulation"
                        : "Hardware"}
                  </small>
                </div>
                <ResultStatus status={m.status} />
              </div>
            ))
          ) : (
            <Empty text="No missions recorded" />
          )}
        </Card>
      </div>
      <Card
        title="Recent alerts and activity"
        className="mt"
        action={<Activity size={17} color="var(--accent)" />}
      >
        {!logs ? (
          <Loading />
        ) : logs.logs.length ? (
          logs.logs.slice(0, 5).map((l) => (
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
    </>
  );
}
