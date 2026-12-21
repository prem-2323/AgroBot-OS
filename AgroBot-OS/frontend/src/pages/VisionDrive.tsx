import React, { useEffect, useState } from "react";
import { api } from "../services/api";
import { BotStateSnapshot } from "../types";

export const VisionDrive: React.FC<{ state: BotStateSnapshot }> = ({ state }) => {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (state.mode !== "vision") {
      api.setMode("vision").catch(() => {});
    }
    const id = setInterval(() => setTick((t) => t + 1), 250);
    return () => clearInterval(id);
  }, []);

  const v = state.vision;

  return (
    <div className="space-y-3">
      <div className="rounded-2xl border border-[#ff6a1f]/50 bg-[#ff6a1f]/10 p-3 text-xs text-[#f3ebdd] flex items-start gap-2.5">
        <i className="fa-solid fa-triangle-exclamation mt-0.5 text-[#ff6a1f]" />
        <span>
          <strong>Experimental Camera-Only Navigation:</strong> Monocular OpenCV crop-row tracking cannot guarantee obstacle avoidance (nearby, transparent, low-light, or out-of-FOV objects). Keep speed low and supervise at all times. Robot stops automatically if confidence drops or frames become stale.
        </span>
      </div>

      <div className="grid gap-3 lg:grid-cols-3">
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4 lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-bold text-[#f3ebdd]">
              <i className="fa-solid fa-eye text-[#ff6a1f]" />
              OpenCV Crop-Row Overlay
            </div>
            <span className="rounded-full bg-[#012321] border border-[#0d5753] px-3 py-0.5 font-mono text-xs text-[#ff6a1f]">
              {v.recommended_action} · Conf {Math.round(v.confidence * 100)}%
            </span>
          </div>
          <div className="overflow-hidden rounded-xl border border-[#0d5753] bg-black h-64 lg:h-[350px]">
            <img
              src={`/api/camera/vision-overlay?t=${tick}`}
              alt="Vision Navigation Overlay"
              className="h-full w-full object-cover"
            />
          </div>
        </div>

        <div className="space-y-3">
          <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-4 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
              <i className="fa-solid fa-compass mr-1.5" /> Steering Telemetry
            </h3>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-2.5">
                <div className="text-[#d4cab8]">Action</div>
                <div className="mt-0.5 text-sm font-extrabold text-[#f3ebdd]">{v.recommended_action}</div>
              </div>
              <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-2.5">
                <div className="text-[#d4cab8]">Confidence</div>
                <div className="mt-0.5 text-sm font-extrabold text-[#ff6a1f]">{Math.round(v.confidence * 100)}%</div>
              </div>
              <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-2.5">
                <div className="text-[#d4cab8]">Steering Error</div>
                <div className="mt-0.5 font-mono text-sm font-bold text-[#f3ebdd]">
                  {v.steering_error >= 0 ? `+${v.steering_error}` : v.steering_error}
                </div>
              </div>
              <div className="rounded-xl bg-[#012321] border border-[#0d5753] p-2.5">
                <div className="text-[#d4cab8]">PWM L / R</div>
                <div className="mt-0.5 font-mono text-sm font-bold text-[#f3ebdd]">
                  {v.left_speed ?? 0}% / {v.right_speed ?? 0}%
                </div>
              </div>
            </div>
            <div className="text-xs text-[#d4cab8]">Status: {v.reason}</div>

            <div className="pt-2">
              {!state.vision_active ? (
                <button
                  disabled={state.safety.estop_latched}
                  onClick={() => api.startVision()}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#ff6a1f] py-2.5 text-xs font-extrabold text-[#012321] hover:bg-[#ff7f3f] disabled:opacity-40"
                >
                  <i className="fa-solid fa-play" /> Start Supervised Vision Drive
                </button>
              ) : (
                <button
                  onClick={() => api.stopVision()}
                  className="flex w-full items-center justify-center gap-2 rounded-xl bg-red-600 py-2.5 text-xs font-bold text-white hover:bg-red-500"
                >
                  <i className="fa-solid fa-stop" /> Stop Vision Drive
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
