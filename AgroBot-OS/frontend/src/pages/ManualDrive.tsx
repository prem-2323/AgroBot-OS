import React, { useCallback, useEffect, useRef, useState } from "react";
import { VirtualJoystick } from "../components/VirtualJoystick";
import { api } from "../services/api";
import { BotStateSnapshot } from "../types";

interface ManualDriveProps {
  state: BotStateSnapshot;
  sendMove: (left: number, right: number) => void;
  sendStop: () => void;
}

export const ManualDrive: React.FC<ManualDriveProps> = ({ state, sendMove, sendStop }) => {
  const [speed, setSpeed] = useState(30);
  const holdTimer = useRef<number | null>(null);
  const maxAllowed = state.safety.max_motor_speed;

  const stopHolding = useCallback(() => {
    if (holdTimer.current !== null) {
      clearInterval(holdTimer.current);
      holdTimer.current = null;
    }
    sendStop();
    api.stopMotor().catch(() => {});
  }, [sendStop]);

  const startHolding = (direction: string) => {
    if (state.safety.estop_latched) return;
    api.moveDirection(direction, speed).catch(() => {});
    if (holdTimer.current !== null) clearInterval(holdTimer.current);
    holdTimer.current = window.setInterval(() => {
      api.moveDirection(direction, speed).catch(() => {});
    }, 150);
  };

  useEffect(() => {
    const onBlur = () => stopHolding();
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("blur", onBlur);
      stopHolding();
    };
  }, [stopHolding]);

  useEffect(() => {
    const activeKeys = new Set<string>();
    const mapKey = (k: string): string | null => {
      switch (k.toLowerCase()) {
        case "w":
        case "arrowup":
          return "forward";
        case "s":
        case "arrowdown":
          return "backward";
        case "a":
        case "arrowleft":
          return "rotate_left";
        case "d":
        case "arrowright":
          return "rotate_right";
        default:
          return null;
      }
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.repeat || state.safety.estop_latched) return;
      const dir = mapKey(e.key);
      if (dir) {
        activeKeys.add(e.key.toLowerCase());
        startHolding(dir);
      } else if (e.key === " ") {
        e.preventDefault();
        stopHolding();
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      if (activeKeys.has(e.key.toLowerCase())) {
        activeKeys.delete(e.key.toLowerCase());
        if (activeKeys.size === 0) stopHolding();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [speed, state.safety.estop_latched, stopHolding]);

  const disabled = state.safety.estop_latched;

  return (
    <div className="grid gap-3 lg:grid-cols-3">
      <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5 lg:col-span-2">
        <div className="mb-2.5 flex items-center justify-between">
          <h2 className="text-sm font-bold text-[#f3ebdd]">
            <i className="fa-solid fa-video mr-2 text-[#ff6a1f]" />
            Live Camera View
          </h2>
          <span className="rounded-full bg-[#012321] border border-[#0d5753] px-3 py-0.5 font-mono text-xs text-[#ff6a1f]">
            L: {state.esp32.left_speed}% | R: {state.esp32.right_speed}%
          </span>
        </div>
        <div className="overflow-hidden rounded-xl border border-[#0d5753] bg-black h-64 lg:h-[360px]">
          <img src="/api/camera/stream" alt="Manual Drive Cam" className="h-full w-full object-cover" />
        </div>
        <p className="mt-2 text-xs text-[#d4cab8]">
          <i className="fa-solid fa-keyboard mr-1.5 text-[#ff6a1f]" />
          Keyboard: <kbd className="rounded bg-[#012321] border border-[#0d5753] px-1.5 py-0.5 text-[#f3ebdd]">W A S D</kbd> or Arrow keys to drive,{" "}
          <kbd className="rounded bg-[#012321] border border-[#0d5753] px-1.5 py-0.5 text-[#f3ebdd]">Space</kbd> to stop. Releasing control or losing browser focus stops motors automatically.
        </p>
      </div>

      <div className="space-y-3">
        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
              <i className="fa-solid fa-gauge mr-1.5" /> Motor Speed Limit
            </span>
            <span className="font-mono text-sm font-extrabold text-[#f3ebdd]">{speed}%</span>
          </div>
          <input
            type="range"
            min={10}
            max={maxAllowed}
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))}
            className="w-full accent-[#ff6a1f]"
          />
          <div className="mt-1 flex justify-between text-[11px] text-[#d4cab8]">
            <span>10%</span>
            <span>Safety cap: {maxAllowed}%</span>
          </div>
        </div>

        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
          <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
            <i className="fa-solid fa-arrows-up-down-left-right mr-1.5" /> Directional Pad
          </h3>
          <div className="mx-auto grid w-48 grid-cols-3 gap-1.5">
            <div />
            <button
              disabled={disabled}
              onPointerDown={() => startHolding("forward")}
              onPointerUp={stopHolding}
              onPointerLeave={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-[#0d5753] bg-[#012321] text-[#f3ebdd] active:bg-[#ff6a1f] active:text-[#012321] disabled:opacity-40"
            >
              <i className="fa-solid fa-arrow-up text-lg" />
            </button>
            <div />
            <button
              disabled={disabled}
              onPointerDown={() => startHolding("rotate_left")}
              onPointerUp={stopHolding}
              onPointerLeave={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-[#0d5753] bg-[#012321] text-[#f3ebdd] active:bg-[#ff6a1f] active:text-[#012321] disabled:opacity-40"
            >
              <i className="fa-solid fa-rotate-left" />
            </button>
            <button
              onClick={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-red-500/70 bg-red-600/80 text-white hover:bg-red-500"
            >
              <i className="fa-solid fa-stop" />
            </button>
            <button
              disabled={disabled}
              onPointerDown={() => startHolding("rotate_right")}
              onPointerUp={stopHolding}
              onPointerLeave={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-[#0d5753] bg-[#012321] text-[#f3ebdd] active:bg-[#ff6a1f] active:text-[#012321] disabled:opacity-40"
            >
              <i className="fa-solid fa-rotate-right" />
            </button>
            <button
              disabled={disabled}
              onPointerDown={() => startHolding("left")}
              onPointerUp={stopHolding}
              onPointerLeave={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-[#0d5753] bg-[#012321] text-[#f3ebdd] active:bg-[#ff6a1f] active:text-[#012321] disabled:opacity-40"
            >
              <i className="fa-solid fa-arrow-left" />
            </button>
            <button
              disabled={disabled}
              onPointerDown={() => startHolding("backward")}
              onPointerUp={stopHolding}
              onPointerLeave={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-[#0d5753] bg-[#012321] text-[#f3ebdd] active:bg-[#ff6a1f] active:text-[#012321] disabled:opacity-40"
            >
              <i className="fa-solid fa-arrow-down text-lg" />
            </button>
            <button
              disabled={disabled}
              onPointerDown={() => startHolding("right")}
              onPointerUp={stopHolding}
              onPointerLeave={stopHolding}
              className="flex h-12 items-center justify-center rounded-xl border border-[#0d5753] bg-[#012321] text-[#f3ebdd] active:bg-[#ff6a1f] active:text-[#012321] disabled:opacity-40"
            >
              <i className="fa-solid fa-arrow-right" />
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-[#0d5753] bg-[#02413e] p-3.5">
          <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#ff6a1f]">
            <i className="fa-solid fa-gamepad mr-1.5" /> Virtual Joystick
          </h3>
          <VirtualJoystick
            maxSpeed={speed}
            disabled={disabled}
            onChange={(l, r) => sendMove(l, r)}
            onRelease={stopHolding}
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <button
            disabled={disabled}
            onClick={() => api.setPump(!state.esp32.pump_on)}
            className={`flex items-center justify-center gap-2 rounded-xl border py-2.5 text-xs font-bold transition ${
              state.esp32.pump_on
                ? "border-[#ff6a1f] bg-[#ff6a1f] text-[#012321]"
                : "border-[#0d5753] bg-[#02413e] text-[#f3ebdd]"
            }`}
          >
            <i className="fa-solid fa-droplet" />
            Pump {state.esp32.pump_on ? "ON" : "OFF"}
          </button>
          <button
            onClick={() => api.setLight(!state.esp32.light_on)}
            className={`flex items-center justify-center gap-2 rounded-xl border py-2.5 text-xs font-bold transition ${
              state.esp32.light_on
                ? "border-[#f3ebdd] bg-[#f3ebdd] text-[#013230]"
                : "border-[#0d5753] bg-[#02413e] text-[#f3ebdd]"
            }`}
          >
            <i className="fa-solid fa-lightbulb" />
            Lights {state.esp32.light_on ? "ON" : "OFF"}
          </button>
        </div>
      </div>
    </div>
  );
};
