import React, { useEffect, useState } from "react";
import { api } from "../services/api";

export const Settings: React.FC = () => {
  const [cfg, setCfg] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    api.getSettings().then(setCfg).catch(() => {});
  }, []);

  if (!cfg) {
    return <div className="text-xs text-[#d4cab8]">Loading settings...</div>;
  }

  const handleSave = async () => {
    try {
      const updated = await api.updateSettings({
        max_motor_speed: Number(cfg.max_motor_speed),
        default_motor_speed: Number(cfg.default_motor_speed),
        pump_max_duration_sec: Number(cfg.pump_max_duration_sec),
        vision_min_confidence: Number(cfg.vision_min_confidence),
        vision_base_speed: Number(cfg.vision_base_speed),
      });
      setCfg(updated);
      setMsg("Settings saved.");
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  return (
    <div className="max-w-2xl space-y-4 rounded-2xl border border-[#0d5753] bg-[#02413e] p-5">
      <h2 className="text-sm font-bold text-[#f3ebdd]">Calibration &amp; Safety Limits</h2>

      <div className="grid gap-4 sm:grid-cols-2 text-xs">
        <label className="space-y-1">
          <span className="text-[#d4cab8]">Max Motor Speed (%)</span>
          <input
            type="number"
            min={10}
            max={100}
            value={cfg.max_motor_speed}
            onChange={(e) => setCfg({ ...cfg, max_motor_speed: e.target.value })}
            className="w-full rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-2 text-[#f3ebdd]"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[#d4cab8]">Default Motor Speed (%)</span>
          <input
            type="number"
            min={10}
            max={100}
            value={cfg.default_motor_speed}
            onChange={(e) => setCfg({ ...cfg, default_motor_speed: e.target.value })}
            className="w-full rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-2 text-[#f3ebdd]"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[#d4cab8]">Pump Max Duration (sec)</span>
          <input
            type="number"
            step={0.5}
            min={0.5}
            max={10}
            value={cfg.pump_max_duration_sec}
            onChange={(e) => setCfg({ ...cfg, pump_max_duration_sec: e.target.value })}
            className="w-full rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-2 text-[#f3ebdd]"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[#d4cab8]">Vision Min Confidence (0.1–0.95)</span>
          <input
            type="number"
            step={0.05}
            min={0.1}
            max={0.95}
            value={cfg.vision_min_confidence}
            onChange={(e) => setCfg({ ...cfg, vision_min_confidence: e.target.value })}
            className="w-full rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-2 text-[#f3ebdd]"
          />
        </label>
      </div>

      <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-3.5 text-xs text-[#d4cab8] space-y-1">
        <div>Mode: <strong className="text-[#ff6a1f]">{cfg.simulation_mode ? "SIMULATION" : "HARDWARE"}</strong></div>
        <div>Serial Port: <strong className="text-[#f3ebdd]">{cfg.serial_port}</strong> @ {cfg.serial_baud} baud</div>
        <div>Heartbeat: {cfg.heartbeat_interval_ms} ms · Watchdog Timeout: {cfg.watchdog_timeout_ms} ms</div>
      </div>

      <div className="flex items-center gap-3">
        <button
          onClick={handleSave}
          className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-4 py-2.5 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f]"
        >
          <i className="fa-solid fa-floppy-disk" /> Save Calibration
        </button>
        {msg && <span className="text-xs font-semibold text-[#ff6a1f]">{msg}</span>}
      </div>
    </div>
  );
};
