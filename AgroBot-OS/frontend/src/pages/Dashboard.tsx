import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { BotStateSnapshot, EventLogRecord, OperatingMode } from "../types";

interface DashboardProps {
  state: BotStateSnapshot;
  onNavigate: (page: string) => void;
}

const MODES: { id: OperatingMode; label: string; desc: string; icon: string }[] = [
  { id: "manual", label: "Manual", desc: "Joystick / WASD", icon: "fa-solid fa-gamepad" },
  { id: "route", label: "Route", desc: "Timed sequence", icon: "fa-solid fa-route" },
  { id: "vision", label: "Vision", desc: "Crop-row CV", icon: "fa-solid fa-eye" },
  { id: "ai", label: "AI Care", desc: "Maize disease", icon: "fa-solid fa-leaf" },
];

export const Dashboard: React.FC<DashboardProps> = ({ state, onNavigate }) => {
  const [logs, setLogs] = useState<EventLogRecord[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getLogs().then((d) => setLogs(d.logs.slice(0, 8))).catch(() => {});
    const id = setInterval(() => {
      api.getLogs().then((d) => setLogs(d.logs.slice(0, 8))).catch(() => {});
    }, 3000);
    return () => clearInterval(id);
  }, []);

  const switchMode = async (mode: OperatingMode) => {
    setBusy(true);
    try {
      await api.setMode(mode);
    } finally {
      setBusy(false);
    }
  };

  const camSrc =
    state.mode === "vision"
      ? `/api/camera/vision-overlay?t=${Math.floor(Date.now() / 250)}`
      : "/api/camera/stream";

  return (
    <div className="space-y-3">
      {/* Compact Startup Hero Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-[#0d5753] bg-gradient-to-r from-[#012321] via-[#02413e] to-[#013230] px-4 py-3 shadow-lg">
        <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-full bg-[#ff6a1f]/15 border border-[#ff6a1f]/40 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#ff6a1f]">
                <i className="fa-solid fa-wand-magic-sparkles" />
                AgroBot OS V1
              </span>
              <h1 className="text-lg font-extrabold tracking-tight text-[#f3ebdd] lg:text-xl">
                Autonomous Crop Care &amp; <span className="text-[#ff6a1f]">Vision Navigation</span>
              </h1>
            </div>
            <p className="mt-0.5 text-xs text-[#d4cab8]">
              Real-time maize disease detection, supervised crop-row steering, and wireless actuator control on Raspberry Pi 5 &amp; ESP32.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 shrink-0">
            <button
              onClick={() => onNavigate("disease")}
              className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-3.5 py-2 text-xs font-extrabold text-[#012321] shadow-md shadow-[#ff6a1f]/25 hover:bg-[#ff7f3f] transition"
            >
              Launch AI Patrol <i className="fa-solid fa-arrow-right" />
            </button>
            <button
              onClick={() => onNavigate("manual")}
              className="rounded-xl bg-[#f3ebdd] px-3.5 py-2 text-xs font-bold text-[#013230] hover:bg-white transition"
            >
              <i className="fa-solid fa-gamepad mr-1.5 text-[#ff6a1f]" />
              Manual Drive
            </button>
          </div>
        </div>
      </div>

      {/* Hardware & Architecture Summary */}
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <div className="rounded-xl border border-[#0d5753] bg-[#02413e] p-3">
          <div className="flex items-center justify-between text-[11px] font-semibold text-[#d4cab8]">
            <span>Raspberry Pi 5</span>
            <i className="fa-solid fa-microchip text-[#ff6a1f]" />
          </div>
          <div className="mt-1 text-base font-extrabold text-[#f3ebdd]">
            {state.telemetry.ram_total_gb} GB RAM
          </div>
          <div className="text-[11px] text-[#d4cab8]">
            CPU {state.telemetry.cpu_percent}% · RAM {state.telemetry.ram_percent}%
          </div>
        </div>

        <div className="rounded-xl border border-[#0d5753] bg-[#02413e] p-3">
          <div className="flex items-center justify-between text-[11px] font-semibold text-[#d4cab8]">
            <span>ESP32 Controller</span>
            <i className="fa-solid fa-wave-square text-[#ff6a1f]" />
          </div>
          <div className="mt-1 text-base font-extrabold text-[#f3ebdd]">
            {state.esp32.connected ? "Connected" : "Offline"}
          </div>
          <div className="text-[11px] text-[#d4cab8]">
            {state.esp32.simulation ? "Simulated UART" : state.esp32.port} · HB #{state.esp32.heartbeat_count}
          </div>
        </div>

        <div className="rounded-xl border border-[#0d5753] bg-[#02413e] p-3">
          <div className="flex items-center justify-between text-[11px] font-semibold text-[#d4cab8]">
            <span>AI Engine</span>
            <i className="fa-solid fa-brain text-[#ff6a1f]" />
          </div>
          <div className="mt-1 text-base font-extrabold text-[#f3ebdd]">ONNX Runtime</div>
          <div className="truncate text-[11px] text-[#d4cab8]">
            {state.ai.model_loaded ? state.ai.model_name : "Model unavailable"}
          </div>
        </div>

        <div className="rounded-xl bg-[#f3ebdd] p-3 text-[#013230] shadow-md">
          <div className="flex items-center justify-between text-[11px] font-bold text-[#013230]/80">
            <span>Navigation Stack</span>
            <i className="fa-solid fa-compass text-[#ff6a1f]" />
          </div>
          <div className="mt-1 text-base font-extrabold">Camera Only</div>
          <div className="text-[11px] font-medium text-[#013230]/75">
            No GPS · No IMU · No Encoders
          </div>
        </div>
      </div>

      {/* Main Grid: Camera + Controls */}
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3 lg:col-span-2 flex flex-col">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <i className="fa-solid fa-video text-[#ff6a1f]" />
              <span className="text-xs font-bold tracking-wide text-[#f3ebdd]">
                CAM 01 · {state.simulation_mode ? "SIMULATED PREVIEW" : "LIVE USB WEBCAM"}
              </span>
            </div>
            <div className="flex items-center gap-2 text-[11px]">
              <span className="rounded-full bg-[#012321] border border-[#0d5753] px-2.5 py-0.5 font-medium text-[#f3ebdd]">
                {state.camera.resolution} @ {state.camera.fps} FPS
              </span>
              {state.mode === "vision" && (
                <span className="rounded-full bg-[#ff6a1f] px-2.5 py-0.5 font-bold text-[#012321]">
                  {state.vision.recommended_action} ({Math.round(state.vision.confidence * 100)}%)
                </span>
              )}
            </div>
          </div>

          <div className="relative overflow-hidden rounded-xl border border-[#0d5753] bg-black h-56 lg:h-[260px]">
            <img
              src={state.mode === "vision" ? "/api/camera/stream" : camSrc}
              alt="AgroBot Camera Feed"
              className="h-full w-full object-cover"
            />
            {state.safety.estop_latched && (
              <div className="absolute inset-0 flex items-center justify-center bg-red-950/75 backdrop-blur-xs">
                <div className="flex items-center gap-2 rounded-xl border border-red-400 bg-red-900/95 px-5 py-2.5 text-sm font-extrabold text-white">
                  <i className="fa-solid fa-triangle-exclamation" />
                  EMERGENCY STOP LATCHED
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-3">
          <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
              <i className="fa-solid fa-sliders mr-1.5" /> Operating Mode
            </h3>
            <div className="grid grid-cols-2 gap-2">
              {MODES.map((m) => {
                const active = state.mode === m.id;
                return (
                  <button
                    key={m.id}
                    disabled={busy}
                    onClick={() => switchMode(m.id)}
                    className={`rounded-xl border px-3 py-2 text-left transition ${
                      active
                        ? "border-[#ff6a1f] bg-[#ff6a1f] text-[#012321] shadow-md shadow-[#ff6a1f]/20"
                        : "border-[#0d5753] bg-[#012321] text-[#f3ebdd] hover:border-[#ff6a1f]/60"
                    }`}
                  >
                    <div className="text-xs font-bold flex items-center gap-1.5">
                      <i className={m.icon} /> {m.label}
                    </div>
                    <div className={`text-[10px] ${active ? "text-[#012321]/80 font-medium" : "text-[#d4cab8]"}`}>
                      {m.desc}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
              <i className="fa-solid fa-gears mr-1.5" /> Actuators &amp; Thermal
            </h3>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-2">
                <div className="text-[11px] text-[#d4cab8]">Left / Right PWM</div>
                <div className="mt-0.5 font-mono font-bold text-[#f3ebdd]">
                  {state.esp32.left_speed}% / {state.esp32.right_speed}%
                </div>
              </div>
              <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-2">
                <div className="flex items-center gap-1 text-[11px] text-[#d4cab8]">
                  <i className="fa-solid fa-temperature-half text-[#ff6a1f]" /> Pi Temp
                </div>
                <div className="mt-0.5 font-mono font-bold text-[#f3ebdd]">
                  {state.telemetry.temperature_c !== null ? `${state.telemetry.temperature_c}°C` : "N/A (Host)"}
                </div>
              </div>
            </div>

            <div className="mt-2.5 grid grid-cols-2 gap-2">
              <button
                onClick={() => api.setPump(!state.esp32.pump_on)}
                disabled={state.safety.estop_latched}
                className={`flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-bold transition ${
                  state.esp32.pump_on
                    ? "border-[#ff6a1f] bg-[#ff6a1f] text-[#012321]"
                    : "border-[#0d5753] bg-[#012321] text-[#f3ebdd] hover:border-[#ff6a1f]"
                }`}
              >
                <i className="fa-solid fa-droplet" />
                Pump {state.esp32.pump_on ? "ON" : "OFF"}
              </button>

              <button
                onClick={() => api.setLight(!state.esp32.light_on)}
                className={`flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-bold transition ${
                  state.esp32.light_on
                    ? "border-[#f3ebdd] bg-[#f3ebdd] text-[#013230]"
                    : "border-[#0d5753] bg-[#012321] text-[#f3ebdd] hover:border-[#f3ebdd]"
                }`}
              >
                <i className="fa-solid fa-lightbulb" />
                Lights {state.esp32.light_on ? "ON" : "OFF"}
              </button>
            </div>
          </div>

          <div className="rounded-2xl bg-[#f3ebdd] p-3.5 text-[#013230] shadow-md">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-[#013230]/80">
                <i className="fa-solid fa-leaf mr-1.5 text-[#ff6a1f]" /> AI Crop Inspection
              </h3>
              <button
                onClick={() => onNavigate("disease")}
                className="text-xs font-bold text-[#ff6a1f] hover:underline"
              >
                Open Inspector <i className="fa-solid fa-arrow-right ml-0.5" />
              </button>
            </div>
            {state.ai.last_result ? (
              <div className="mt-1.5">
                <div className="text-base font-extrabold">
                  {state.ai.last_result.status === "maize_leaf"
                    ? state.ai.last_result.condition?.replace(/_/g, " ")
                    : "No Maize Leaf Detected"}
                </div>
                <div className="text-[11px] font-semibold text-[#013230]/75">
                  Confidence: {Math.round((state.ai.last_result.confidence || 0) * 100)}% ·{" "}
                  {state.ai.last_result.latency_ms ?? 0} ms
                </div>
              </div>
            ) : (
              <div className="mt-1.5 text-xs text-[#013230]/75">
                Ready for maize leaf classification. Click Open Inspector to start.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Event Logs */}
      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
            <i className="fa-solid fa-terminal mr-1.5" /> Recent System Events
          </h3>
          {state.simulation_mode && (
            <span className="flex items-center gap-1.5 text-xs font-medium text-[#f3ebdd]">
              <i className="fa-solid fa-triangle-exclamation text-[#ff6a1f]" />
              Simulation Mode active — physical outputs disabled
            </span>
          )}
        </div>
        <div className="max-h-24 space-y-1 overflow-y-auto font-mono text-[11px]">
          {logs.map((log) => (
            <div key={log.id} className="flex gap-2 border-b border-[#0d5753]/60 py-1">
              <span className="text-[#d4cab8]">{log.timestamp.slice(11, 19)}</span>
              <span
                className={
                  log.level === "CRITICAL" || log.level === "ERROR"
                    ? "text-red-400 font-bold"
                    : log.level === "WARNING"
                    ? "text-[#ff6a1f] font-semibold"
                    : "text-[#f3ebdd]"
                }
              >
                [{log.level}]
              </span>
              <span className="text-[#ff6a1f]/90">{log.source}:</span>
              <span className="text-[#f3ebdd]/90">{log.message}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
