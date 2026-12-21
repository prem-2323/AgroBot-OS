import React from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { TelemetryPoint } from "../hooks/useAgroBotSocket";
import { BotStateSnapshot } from "../types";

interface HardwareMonitoringProps {
  state: BotStateSnapshot;
  history: TelemetryPoint[];
}

export const HardwareMonitoring: React.FC<HardwareMonitoringProps> = ({ state, history }) => {
  const t = state.telemetry;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
          <div className="text-xs font-bold text-[#ff6a1f]">CPU Usage</div>
          <div className="mt-1 text-2xl font-extrabold text-[#f3ebdd]">{t.cpu_percent}%</div>
          <div className="text-xs text-[#d4cab8]">{t.platform} · {t.arch}</div>
        </div>
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
          <div className="text-xs font-bold text-[#ff6a1f]">Memory (RAM)</div>
          <div className="mt-1 text-2xl font-extrabold text-[#f3ebdd]">{t.ram_percent}%</div>
          <div className="text-xs text-[#d4cab8]">{t.ram_used_gb} / {t.ram_total_gb} GB</div>
        </div>
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
          <div className="text-xs font-bold text-[#ff6a1f]">CPU Temperature</div>
          <div className="mt-1 text-2xl font-extrabold text-[#f3ebdd]">
            {t.temperature_c !== null ? `${t.temperature_c}°C` : "N/A"}
          </div>
          <div className="text-xs text-[#d4cab8]">Raspberry Pi thermal sensor</div>
        </div>
        <div className="rounded-2xl bg-[#f3ebdd] p-4 text-[#013230]">
          <div className="text-xs font-extrabold text-[#ff6a1f]">ESP32 UART Link</div>
          <div className="mt-1 text-2xl font-extrabold">
            {state.esp32.connected ? "ONLINE" : "OFFLINE"}
          </div>
          <div className="text-xs text-[#013230]/75">
            Ack: {state.esp32.last_ack || "None"}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
        <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
          Real-Time CPU &amp; RAM Utilization
        </h3>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history}>
              <CartesianGrid strokeDasharray="3 3" stroke="#0d5753" />
              <XAxis dataKey="time" stroke="#d4cab8" fontSize={11} />
              <YAxis domain={[0, 100]} stroke="#d4cab8" fontSize={11} />
              <Tooltip
                contentStyle={{ backgroundColor: "#012321", borderColor: "#0d5753", color: "#f3ebdd" }}
              />
              <Line type="monotone" dataKey="cpu" stroke="#ff6a1f" strokeWidth={2.5} dot={false} name="CPU %" />
              <Line type="monotone" dataKey="ram" stroke="#f3ebdd" strokeWidth={2} dot={false} name="RAM %" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
};
