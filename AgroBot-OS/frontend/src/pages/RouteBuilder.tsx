import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { BotStateSnapshot, RouteStep, SavedRoute } from "../types";

const DEFAULT_STEPS: RouteStep[] = [
  { direction: "forward", speed: 30, duration: 2 },
  { direction: "right", speed: 30, duration: 2 },
  { direction: "forward", speed: 30, duration: 2 },
  { direction: "stop", speed: 0, duration: 2 },
];

export const RouteBuilder: React.FC<{ state: BotStateSnapshot }> = ({ state }) => {
  const [name, setName] = useState("Field Row Demo");
  const [steps, setSteps] = useState<RouteStep[]>(DEFAULT_STEPS);
  const [savedRoutes, setSavedRoutes] = useState<SavedRoute[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const loadRoutes = () => {
    api.getRoutes().then((d) => setSavedRoutes(d.routes)).catch(() => {});
  };

  useEffect(() => {
    loadRoutes();
  }, []);

  const totalDuration = steps.reduce((acc, s) => acc + Number(s.duration || 0), 0);

  const updateStep = (idx: number, patch: Partial<RouteStep>) => {
    setSteps((prev) => prev.map((s, i) => (i === idx ? { ...s, ...patch } : s)));
  };

  const moveStep = (idx: number, delta: number) => {
    const target = idx + delta;
    if (target < 0 || target >= steps.length) return;
    const copy = [...steps];
    const [item] = copy.splice(idx, 1);
    copy.splice(target, 0, item);
    setSteps(copy);
  };

  const handleSave = async () => {
    try {
      await api.saveRoute(name, steps);
      setMsg(`Saved route "${name}"`);
      loadRoutes();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const handleExecute = async () => {
    try {
      await api.executeRoute(name, steps);
      setMsg(`Executing "${name}"...`);
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const copyJson = () => {
    navigator.clipboard.writeText(JSON.stringify({ name, steps }, null, 2));
    setMsg("Copied mission JSON to clipboard");
  };

  return (
    <div className="space-y-3">
      <div className="rounded-2xl border border-[#ff6a1f]/50 bg-[#ff6a1f]/10 p-3 text-xs text-[#f3ebdd] flex items-start gap-2.5">
        <i className="fa-solid fa-triangle-exclamation mt-0.5 text-[#ff6a1f]" />
        <span>
          <strong>Timed Navigation Notice:</strong> Without wheel encoders or an IMU, timed movements cannot guarantee exact distances or 90° turns. Wheel slip, battery voltage, and soil conditions affect actual travel. Always supervise operation.
        </span>
      </div>

      <div className="grid gap-3 lg:grid-cols-3">
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4 lg:col-span-2 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-1.5 text-sm font-bold text-[#f3ebdd] outline-none focus:border-[#ff6a1f]"
              placeholder="Mission name"
            />
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => setSteps((s) => [...s, { direction: "forward", speed: 30, duration: 2 }])}
                className="flex items-center gap-1.5 rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-1.5 text-xs font-bold text-[#f3ebdd] hover:border-[#ff6a1f]"
              >
                <i className="fa-solid fa-plus text-[#ff6a1f]" /> Add Movement
              </button>
              <button
                onClick={handleSave}
                className="flex items-center gap-1.5 rounded-xl bg-[#f3ebdd] px-3 py-1.5 text-xs font-bold text-[#013230] hover:bg-white"
              >
                <i className="fa-solid fa-floppy-disk" /> Save
              </button>
              <button
                onClick={copyJson}
                className="flex items-center gap-1.5 rounded-xl border border-[#0d5753] bg-[#012321] px-3 py-1.5 text-xs font-semibold text-[#d4cab8]"
              >
                <i className="fa-solid fa-copy" /> Copy JSON
              </button>
            </div>
          </div>

          <div className="space-y-2 max-h-[290px] overflow-y-auto pr-1">
            {steps.map((step, idx) => {
              const isCurrent = state.route.running && state.route.current_step_index === idx;
              return (
                <div
                  key={idx}
                  className={`grid grid-cols-12 items-center gap-2 rounded-xl border p-2 ${
                    isCurrent
                      ? "border-[#ff6a1f] bg-[#ff6a1f]/15"
                      : "border-[#0d5753] bg-[#012321]"
                  }`}
                >
                  <span className="col-span-2 text-xs font-bold text-[#ff6a1f]">
                    Step {idx + 1}
                  </span>
                  <select
                    value={step.direction}
                    onChange={(e) => updateStep(idx, { direction: e.target.value as any })}
                    className="col-span-4 rounded-lg border border-[#0d5753] bg-[#02413e] px-2 py-1.5 text-xs text-[#f3ebdd]"
                  >
                    <option value="forward">Forward</option>
                    <option value="backward">Backward</option>
                    <option value="left">Gradual Left</option>
                    <option value="right">Gradual Right</option>
                    <option value="rotate_left">Rotate Left</option>
                    <option value="rotate_right">Rotate Right</option>
                    <option value="stop">Stop / Pause</option>
                  </select>
                  <div className="col-span-2 flex items-center gap-1">
                    <input
                      type="number"
                      min={0}
                      max={state.safety.max_motor_speed}
                      value={step.speed}
                      onChange={(e) => updateStep(idx, { speed: Number(e.target.value) })}
                      className="w-full rounded-lg border border-[#0d5753] bg-[#02413e] px-2 py-1.5 text-xs text-[#f3ebdd]"
                    />
                    <span className="text-[11px] text-[#d4cab8]">%</span>
                  </div>
                  <div className="col-span-2 flex items-center gap-1">
                    <input
                      type="number"
                      min={0.5}
                      max={30}
                      step={0.5}
                      value={step.duration}
                      onChange={(e) => updateStep(idx, { duration: Number(e.target.value) })}
                      className="w-full rounded-lg border border-[#0d5753] bg-[#02413e] px-2 py-1.5 text-xs text-[#f3ebdd]"
                    />
                    <span className="text-[11px] text-[#d4cab8]">s</span>
                  </div>
                  <div className="col-span-2 flex justify-end gap-1.5">
                    <button onClick={() => moveStep(idx, -1)} className="p-1 text-[#d4cab8] hover:text-[#f3ebdd]">
                      <i className="fa-solid fa-arrow-up text-xs" />
                    </button>
                    <button onClick={() => moveStep(idx, 1)} className="p-1 text-[#d4cab8] hover:text-[#f3ebdd]">
                      <i className="fa-solid fa-arrow-down text-xs" />
                    </button>
                    <button
                      onClick={() => setSteps((s) => s.filter((_, i) => i !== idx))}
                      className="p-1 text-red-400 hover:text-red-300"
                    >
                      <i className="fa-solid fa-trash text-xs" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#0d5753]">
            <div className="text-xs text-[#d4cab8]">
              Total mission duration: <strong className="text-[#f3ebdd]">{totalDuration.toFixed(1)}s</strong>
              {state.route.running && (
                <span className="ml-3 font-bold text-[#ff6a1f]">
                  Step {state.route.current_step_index + 1}/{state.route.total_steps} ({state.route.step_remaining_sec}s left)
                </span>
              )}
            </div>
            <div className="flex gap-2">
              {!state.route.running ? (
                <button
                  disabled={state.safety.estop_latched || steps.length === 0}
                  onClick={handleExecute}
                  className="flex items-center gap-1.5 rounded-xl bg-[#ff6a1f] px-4 py-2 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f] disabled:opacity-40"
                >
                  <i className="fa-solid fa-play" /> Execute Route
                </button>
              ) : (
                <button
                  onClick={() => api.stopRoute()}
                  className="flex items-center gap-1.5 rounded-xl bg-red-600 px-4 py-2 text-xs font-bold text-white hover:bg-red-500"
                >
                  <i className="fa-solid fa-stop" /> Stop Route
                </button>
              )}
            </div>
          </div>
          {msg && <div className="text-xs font-medium text-[#ff6a1f]">{msg}</div>}
        </div>

        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4">
          <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
            <i className="fa-solid fa-bookmark mr-1.5" /> Saved Routes
          </h3>
          {savedRoutes.length === 0 ? (
            <p className="text-xs text-[#d4cab8]">No saved routes yet. Save your sequence above.</p>
          ) : (
            <div className="space-y-2">
              {savedRoutes.map((r) => (
                <div
                  key={r.id}
                  className="flex items-center justify-between rounded-xl border border-[#0d5753] bg-[#012321] p-3"
                >
                  <button
                    onClick={() => {
                      setName(r.name);
                      setSteps(r.steps);
                    }}
                    className="text-left"
                  >
                    <div className="text-xs font-bold text-[#f3ebdd]">{r.name}</div>
                    <div className="text-[11px] text-[#d4cab8]">
                      {r.steps.length} steps · {r.total_duration_sec.toFixed(1)}s
                    </div>
                  </button>
                  <button
                    onClick={() => api.deleteRoute(r.id).then(loadRoutes)}
                    className="p-1 text-red-400 hover:text-red-300"
                  >
                    <i className="fa-solid fa-trash" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
