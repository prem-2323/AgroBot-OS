import {
  Cpu,
  HardDrive,
  MemoryStick,
  Thermometer,
  Video,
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
import { BotStateSnapshot } from "../types";
import { TelemetryPoint } from "../hooks/useAgroBotSocket";
import { Badge, Card, fmt, Metric, Notice, SectionTitle } from "../ui";
import { chartTooltip } from "./Reports";
export function HardwareMonitoring({
  state,
  history,
  connected,
}: {
  state: BotStateSnapshot;
  history: TelemetryPoint[];
  connected: boolean;
}) {
  const t = state.telemetry,
    esp = state.esp32;
  return (
    <>
      <SectionTitle
        title="Hardware Monitor"
        description="Live host resource readings, controller acknowledgements and camera availability."
        actions={
          <Badge tone={connected ? "good" : "danger"}>
            {connected ? "Live telemetry" : "Disconnected"}
          </Badge>
        }
      />
      {state.simulation_mode && (
        <Notice>
          CPU, RAM, storage and uptime are measured on the host. Arduino Uno is
          simulated;{" "}
          {state.cameras?.left && !state.cameras.left.simulation
            ? "Left camera is live hardware and Right camera is simulated."
            : "dual USB cameras are simulated."}
        </Notice>
      )}
      <div className="grid four">
        <Metric
          label="CPU utilization"
          value={t.cpu_percent + "%"}
          detail={t.platform + " · " + t.arch}
          icon={<Cpu size={19} />}
        />
        <Metric
          label="RAM utilization"
          value={t.ram_percent + "%"}
          detail={t.ram_used_gb + " / " + t.ram_total_gb + " GB"}
          icon={<MemoryStick size={19} />}
        />
        <Metric
          label="CPU temperature"
          value={fmt(t.temperature_c, " °C")}
          detail="Host thermal sensor"
          icon={<Thermometer size={19} />}
        />
        <Metric
          label="Storage used"
          value={t.disk_percent + "%"}
          detail={t.disk_free_gb + " GB free"}
          icon={<HardDrive size={19} />}
        />
      </div>
      <Card
        title="CPU and memory utilization"
        subtitle="Last 60 telemetry snapshots"
        className="mt"
      >
        <div className="chart">
          <ResponsiveContainer>
            <LineChart data={history}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
              <XAxis dataKey="time" />
              <YAxis domain={[0, 100]} />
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
      <div className="grid two mt">
        <Card
          title="Arduino Uno communications"
          action={<Wifi size={19} color="var(--accent)" />}
        >
          <div className="label-value">
            Connection<strong>{esp.connected ? "Connected" : "Offline"}</strong>
          </div>
          <div className="label-value">
            Port / Baud
            <strong>
              {esp.port} @ {esp.baud || 115200}
            </strong>
          </div>
          <div className="label-value">
            Heartbeats<strong>{esp.heartbeat_count}</strong>
          </div>
          <div className="label-value">
            Left / Right Pumps
            <strong>
              {esp.left_pump_on ? "ON" : "OFF"} /{" "}
              {esp.right_pump_on ? "ON" : "OFF"}
            </strong>
          </div>
          <div className="label-value">
            Left / Right LEDs
            <strong>
              {esp.left_light_on ? "ON" : "OFF"} /{" "}
              {esp.right_light_on ? "ON" : "OFF"}
            </strong>
          </div>
          <div className="label-value">
            ACK round trip<strong>{fmt(esp.ack_latency_ms, " ms")}</strong>
          </div>
          <div className="label-value">
            Last acknowledgement<strong>{esp.last_ack || "Unavailable"}</strong>
          </div>
          <div className="label-value">
            Last command<strong>{esp.last_command_ack || "Unavailable"}</strong>
          </div>
          <div className="label-value">
            Watchdog
            <strong>{esp.comm_timed_out ? "Timed out" : "Clear"}</strong>
          </div>
          {esp.last_error && <Notice danger>{esp.last_error}</Notice>}
        </Card>
        <Card
          title="Dual-camera and host diagnostics"
          action={<Video size={19} color="var(--accent)" />}
        >
          <div className="label-value">
            Left Camera (Index {state.cameras?.left?.device_index ?? 0})
            <strong>
              {state.cameras?.left?.healthy ? "Online" : "Offline"} ·{" "}
              {state.cameras?.left?.resolution || state.camera.resolution}
            </strong>
          </div>
          <div className="label-value">
            Right Camera (Index {state.cameras?.right?.device_index ?? 1})
            <strong>
              {state.cameras?.right?.healthy ? "Online" : "Offline"} ·{" "}
              {state.cameras?.right?.resolution || state.camera.resolution}
            </strong>
          </div>
          <div className="label-value">
            Frame rate (L / R)
            <strong>
              {state.cameras?.left?.fps ?? state.camera.fps} /{" "}
              {state.cameras?.right?.fps ?? state.camera.fps} FPS
            </strong>
          </div>
          <div className="label-value">
            Frame age<strong>{state.camera.frame_age_ms} ms</strong>
          </div>
          <div className="label-value">
            Host uptime
            <strong>
              {Math.floor(t.uptime_sec / 3600)}h{" "}
              {Math.floor((t.uptime_sec % 3600) / 60)}m
            </strong>
          </div>
          {state.camera.last_error && (
            <Notice danger>{state.camera.last_error}</Notice>
          )}
        </Card>
      </div>
    </>
  );
}
